"""All payments, meters and rates here are invented."""

import csv
import datetime as dt

import numpy as np
import pytest

from parkrate import effect, rates
from parkrate.fetch import choose, months, spaces
from parkrate.panel import build, minutes

D = dt.date


def test_overlapping_payments_count_one_space_once():
    # 9:00-10:00, then a top-up 9:30-10:30, then a payment before opening time and one past closing.
    got = minutes([(540, 600), (570, 630), (400, 545), (1050, 1200)])
    assert got[0] == 60 and got[1] == 30 and got[8] == 30 and got.sum() == 120


def test_a_payment_inside_a_longer_one_adds_nothing():
    assert minutes([(540, 720), (600, 630)]).sum() == 180


def payments(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["post_id", "street_block", "session_start_dt", "session_end_dt"])
        w.writerows(rows)
    return path


def test_panel_is_the_share_of_spaces_paid_for(tmp_path):
    f = payments(tmp_path / "p.csv", [
        ["a1", "A ST 0", "2026-03-02T09:00:00.000", "2026-03-02T10:00:00.000"],
        ["a2", "A ST 0", "2026-03-02T09:30:00.000", "2026-03-02T10:00:00.000"],
        ["zz", "Z ST 0", "2026-03-02T09:00:00.000", "2026-03-02T10:00:00.000"],  # not a sampled meter
        ["a1", "A ST 0", "2026-03-03T12:00:00.000", "2026-03-03T11:00:00.000"],  # ends before it starts
        ["a1", "A ST 0", "", "2026-03-03T11:00:00.000"]])  # fmt: skip
    names, panel, skipped = build([f], {"A ST 0": ["a1", "a2"]}, D(2026, 3, 2), D(2026, 3, 3))
    assert names == ["A ST 0"] and panel.shape == (1, 2, 9) and skipped == 2
    assert panel[0, 0, 0] == pytest.approx(0.75) and panel.sum() == pytest.approx(0.75)


def test_numbers_as_the_city_writes_them():
    assert [rates.number(t) for t in ("$0.25", "($0.25)", "-$0.25", "58%", "", None)] == [0.25, -0.25, -0.25, 58, None, None]


OLD = """Street Name,From Address Number,To Address Number,Meter Class,Day Type,Time Band,Prior Rate,Adjusted Rate,Final Rate,Occupancy %
100 - 199 ALPHA ST,100,199,Commercial,Weekday,Open-Noon,$2.00,2.00,$2.00,10%
,,,GMP,Weekday,Open-Noon,$2.00,2.25,$2.25,85%
,,,,,Noon-3pm,$3.00,3.00,$3.00,70%
"""
MIDDLE = """Block ID,Street Block,Meter Class,Date Type,Rate,Time Band ID,Occupancy,Final Rate Suggestion
1,ALPHA ST 100,GMP,Weekday,$2.25,1,82%,$0.25
1,ALPHA ST 100,GMP,Weekday,$3.25,2,55%,($0.25)
"""
NEW = """Street Block,Day Type,Time Band,Meter Class,Prior Rate,Payment Rate,Occupancy Percent,Final Rate
ALPHA ST 100,Weekday,Time Band 1,GMP,2.5,0.5,0.75,2.5
ALPHA ST 100,Weekday,Time Band 2,GMP,2.75,0.3,0.6,2.75
"""


def test_three_layouts_give_the_same_blocks(tmp_path):
    for name, text in (("2026-01", OLD), ("2026-02", MIDDLE), ("2026-03", NEW)):
        (tmp_path / f"{name}.csv").write_text(text, encoding="utf-8-sig")
    q = rates.read_all(tmp_path)
    key = ("ALPHA ST 100", "Weekday", 1)
    assert [(v[key]["old"], v[key]["new"], v[key]["occupancy"]) for v in q.values()] == [(2, 2.25, 0.85), (2.25, 2.5, 0.82), (2.5, 2.5, 0.75)]
    assert q["2026-01"]["ALPHA ST 100", "Weekday", 2]["occupancy"] == 0.7
    assert q["2026-02"]["ALPHA ST 100", "Weekday", 2]["new"] == 3 and q["2026-03"][key]["paid"] == 0.5
    assert len(effect.pairs(q)) == 2  # band 2 never starts from the rate the last file ended on


def test_a_file_with_another_layout_is_refused(tmp_path):
    (tmp_path / "2026-01.csv").write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="not a rate change file"):
        rates.read_all(tmp_path)


def invented_quarters(push, seed=1, blocks=2500):
    """Every block drifts back to 70%. A step also moves it by `push` in the other direction."""
    rng, out = np.random.default_rng(seed), []
    for i in range(blocks):
        occ = rng.uniform(0.5, 0.9)
        step = 0.25 if occ >= 0.8 else -0.25 if occ < 0.6 else 0
        then = occ + 0.3 * (0.7 - occ) - np.sign(step) * push + rng.normal(0, 0.03)
        if rng.random() < 0.05:
            then = 1.0  # the city sometimes changes how it estimates a block
        out.append((f"B{i}", 0, occ, step, then, 2.0))
    return out


@pytest.mark.parametrize("push", [0.0, 0.05])
def test_the_price_effect_is_separated_from_drift(push):
    rows = invented_quarters(push)
    for name, (edge, step) in effect.EDGES.items():
        got = effect.estimate(effect.near(rows, edge, step), edge, step)
        assert got == pytest.approx(-push if name == "raise" else push, abs=0.015)
        # The plain before and after change is badly wrong, because blocks drift anyway.
    plain = np.mean([r[4] - r[2] for r in rows if r[3] == 0.25])
    assert abs(plain + push) > 0.02


def test_blocks_the_rule_skipped_are_left_out():
    rows = [("a", 0, 0.82, 0.25, 0.8, 2.0), ("b", 0, 0.82, 0, 0.8, 2.0), ("c", 0, 0.78, 0, 0.8, 2.0), ("d", 0, 0.78, 0, 0.8, 1.0)]
    assert [r[0] for r in effect.near(rows, 0.8, 0.25)] == ["a", "c"]


def test_only_blocks_with_single_space_meters_are_sampled(tmp_path):
    head = "post_id,street_name,street_num,active_meter_flag,meter_type,cap_color,jurisdiction,on_offstreet_type\n"
    rows = [f"a{i},A ST,{100 + i},M,SS,Grey,SFMTA,ON" for i in range(9)]
    rows += [f"b{i},B ST,{100 + i},M,SS,Grey,SFMTA,ON" for i in range(9)] + ["b9,B ST,150,P,MS,Grey,SFMTA,ON"]
    rows += ["a9,A ST,120,M,SS,Yellow,SFMTA,ON", "a8x,A ST,,M,SS,Grey,SFMTA,ON"]
    (tmp_path / "m.csv").write_text(head + "\n".join(rows))
    got = spaces(tmp_path / "m.csv")
    assert list(got) == ["A ST 100"] and len(got["A ST 100"]) == 9
    rated = {("A ST 100", "Weekday", 2): {"occupancy": 0.5}}
    assert choose(got, rated) == (["A ST 100"], 1) and choose(got, {})[1] == 0


def test_months_cross_the_year():
    assert list(months("2026-11", "2027-01")) == [("2026-11", "2026-12"), ("2026-12", "2027-01"), ("2027-01", "2027-02")]
