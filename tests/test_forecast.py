"""Forecasts and rate steps, on invented blocks."""

import csv
import datetime as dt
import io
import json
import os
import re

import numpy as np
import pytest

from parkrate import demo, plan
from parkrate import forecast as fc
from parkrate import recommend as rc
from parkrate.cli import main
from parkrate.train import DATA, FIRST, decisions, errors, run

D = dt.date
CURVE = {"paid": [0.1, 0.3, 0.5, 0.7], "occupancy": [0.4, 0.6, 0.8, 0.9]}
EFFECTS = {"raise": -0.02, "cut": 0.02}


def invented_panel(days=200, blocks=12, seed=3):
    rng = np.random.default_rng(seed)
    base = rng.uniform(0.2, 0.7, (blocks, 1, 1)) + 0.1 * np.sin(np.arange(9) / 3)
    panel = np.clip(base + rng.normal(0, 0.08, (blocks, days, 9)), 0, 1)
    for d in range(days):
        if not fc.open_day(FIRST + dt.timedelta(d)):
            panel[:, d] = 0
    return panel


def test_a_forecast_never_reads_the_last_six_days():
    panel, day = invented_panel(), 120
    changed = panel.copy()
    changed[:, day - 6 :] = 0.99
    a, b = (fc.inputs(fc.blank_closed(p, FIRST), day, 4) for p in (panel, changed))
    assert np.array_equal(a, b) and a.shape == (12, 9, len(fc.NAMES))
    changed[:, day - 7] = 0.99
    assert not np.array_equal(a, fc.inputs(fc.blank_closed(changed, FIRST), day, 4))


def test_a_holiday_last_week_is_not_read_as_an_empty_street():
    panel = np.full((2, 365, 9), 0.5)
    thanksgiving = (D(2026, 11, 26) - FIRST).days
    panel[:, thanksgiving] = 0
    x = fc.inputs(fc.blank_closed(panel, FIRST), thanksgiving + 7, 3)
    assert x[0, 0, 0] == 0.5 and x[0, 0, 5] == 0.5


def test_closed_days_are_not_scored():
    _, _, days = fc.table(invented_panel(365), FIRST, D(2026, 11, 20), D(2026, 12, 26))
    assert D(2026, 11, 26) not in days and D(2026, 12, 25) not in days and all(d.weekday() < 6 for d in days)


def test_model_beats_last_week_on_noisy_streets():
    panel = invented_panel()
    x, y, _ = fc.table(panel, FIRST, D(2026, 3, 9), D(2026, 5, 30))
    tx, ty, _ = fc.table(panel, FIRST, D(2026, 6, 1), D(2026, 7, 11))
    p = fc.predict(fc.fit(x, y, 1), tx)
    assert errors(p, ty)["mae"] < 0.85 * errors(fc.simple(tx)["same hour last week"], ty)["mae"]
    low, high = fc.bounds(p, fc.spread(fc.predict(fc.fit(x, y, 1), x), y))
    assert ((ty >= low) & (ty <= high)).mean() == pytest.approx(0.8, abs=0.05)


def test_curve_reads_the_median_and_never_falls():
    q = {i: {"paid": p, "occupancy": min(1, 0.3 + p)} for i, p in enumerate(np.linspace(0, 0.94, 400))}
    c = rc.curve([q])
    assert rc.occupancy(0.4, c) == pytest.approx(0.7, abs=0.02)
    assert rc.occupancy(0.0, c) == pytest.approx(0.3, abs=0.03) and rc.occupancy(2.0, c) == 1
    assert c["occupancy"] == sorted(c["occupancy"])


@pytest.mark.parametrize("occ, rate, want", [(0.8, 2, 0.25), (0.79, 2, 0), (0.6, 2, 0), (0.59, 2, -0.25), (0.3, 1.0, 0), (0.95, 14.0, 0), (0.95, 13.75, 0.25)])
def test_step_follows_the_band_and_the_legal_range(occ, rate, want):
    assert rc.step(occ, rate) == want


def test_steps_needed():
    assert rc.steps_needed(0.7, EFFECTS) == 0 and rc.steps_needed(0.9, EFFECTS) == 5 and rc.steps_needed(0.5, EFFECTS) == 5
    assert rc.steps_needed(0.9, {"raise": 0.01, "cut": 0.02}) is None  # an effect in the wrong direction never gets there


def test_decisions_count_wrong_way_calls():
    got = decisions({"a": np.array([0.9, 0.5, np.nan])}, np.array([0.5, 0.5, 0.7]))["a"]
    assert got == {"right": 0.5, "wrong_way": 0.5, "cases": 2}


def test_plan_gives_a_step_for_each_block_and_band():
    panel = invented_panel()
    names = [f"B ST {i}" for i in range(12)]
    quarters = {"2026-07": {(n, "Weekday", k): {"old": 2, "new": 2, "occupancy": 0.7, "paid": 0.4} for n in names for k in (1, 2, 3)}}
    x, y, _ = fc.table(panel, FIRST, D(2026, 3, 9), D(2026, 5, 30))
    model = fc.fit(x, y, 1) | {"curve": CURVE, "effects": EFFECTS}
    rows = plan.plan(names, panel, quarters, model, FIRST, D(2026, 6, 1))
    assert len(rows) == 36
    for r in rows:
        assert r["step"] == {"above": 0.25, "inside": 0, "below": -0.25}[r["band"]]
    out = io.StringIO()
    plan.write(rows, out)
    assert len(list(csv.DictReader(io.StringIO(out.getvalue())))) == 36
    last = FIRST + dt.timedelta(panel.shape[1] - 1)
    monday = last + dt.timedelta(7 - last.weekday())
    try:
        assert plan.plan(names, panel, quarters, model, FIRST, monday)
    except ValueError as e:
        assert "pick a Monday" in str(e)
    for bad, message in ((D(2026, 6, 2), "not a Monday"), (D(2026, 1, 5), "pick a Monday"), (D(2027, 1, 4), "pick a Monday")):
        with pytest.raises(ValueError, match=message):
            plan.plan(names, panel, quarters, model, FIRST, bad)


def test_bad_input_is_explained(tmp_path, capsys):
    assert main(["plan", "--data", str(tmp_path), "--week", "2026-12-21"]) == 2
    assert "no rate change files" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["plan", "--week", "soon"])


def test_recorded_results_say_what_the_page_says():
    r = json.loads((DATA / "results.json").read_text())
    s, page = r["scores"], (DATA / "page.html").read_text()
    assert r["best_simple"] == "average of last four weeks" and s["parkrate"]["mae"] < 0.85 * s["same hour last week"]["mae"]
    assert ("is not proven" in page) == (r["gain_95"][0] <= 0)
    for e in r["effects"].values():
        assert abs(e["effect"]) < 0.03


def test_demo_is_self_contained_and_labelled(tmp_path):
    out = tmp_path / "p.html"
    text = demo.run(out)
    page = out.read_text()
    assert not re.search(r"""(src|href)=|https?://|@import|url\(""", page)
    assert "Recorded results" in text and "made-up" in text and "made up" in page


def test_no_payment_or_block_records_are_shipped():
    assert sorted(p.name for p in DATA.iterdir()) == ["model.json", "page.html", "results.json"]
    assert not re.search(r"\b(ST|AVE|BLVD) \d+", (DATA / "model.json").read_text() + (DATA / "results.json").read_text())


@pytest.mark.skipif("PARKRATE_DATA" not in os.environ, reason="set PARKRATE_DATA to the download folder to repeat the real test")
def test_published_results_repeat_on_the_real_files(tmp_path):
    got = run(os.environ["PARKRATE_DATA"], tmp_path)
    want = json.loads((DATA / "results.json").read_text())
    assert got["scores"]["parkrate"]["mae"] == pytest.approx(want["scores"]["parkrate"]["mae"], abs=0.0005)
    assert got["effects"]["cut"]["effect"] == pytest.approx(want["effects"]["cut"]["effect"], abs=0.002)
