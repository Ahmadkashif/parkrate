"""Tune on spring and summer, test on October to December, then fit the model that ships."""

import datetime as dt
import json
from pathlib import Path

import numpy as np

from . import effect, fetch, rates
from . import forecast as fc
from .panel import BANDS, HOURS, build
from .recommend import curve, occupancy, place

DATA = Path(__file__).parent / "data"
D = dt.date
FIRST = D(2026, 1, 1)
FIT, TUNE = (D(2026, 3, 5), D(2026, 7, 31)), (D(2026, 8, 1), D(2026, 9, 30))
TEST = (D(2026, 10, 1), D(2026, 12, 26))
PENALTIES = [1, 100, 10_000]


def load(folder):
    """(blocks, panel, rate files). The panel is kept in panel.npz, since reading payments takes a while."""
    folder = Path(folder)
    quarters = rates.read_all(folder / "rates")
    held = folder / "panel.npz"
    if held.exists():
        z = np.load(held)
        return [str(n) for n in z["names"]], z["panel"], quarters
    spaces = fetch.spaces(folder / "meters.csv")
    chosen, _ = fetch.choose(spaces, quarters[max(quarters)])
    files = sorted((folder / "payments").glob("*.csv"))
    if not files:
        raise ValueError(f"no payment files in {folder / 'payments'}")
    names, panel, _ = build(files, {b: spaces[b] for b in chosen}, FIRST, TEST[1])
    np.savez_compressed(held, names=np.array(names), panel=panel)
    return names, panel, quarters


def errors(p, y):
    """MAE in points of paid share, and weighted percentage error."""
    return {"mae": float(np.abs(p - y).mean()), "wmape": float(np.abs(p - y).sum() / y.sum())}


def gain(p, base, y, rounds=500, seed=34):
    """95% interval of the drop in MAE. Whole weeks are resampled, since days in a week move together."""
    diff = (np.abs(base - y) - np.abs(p - y)).mean((1, 2))
    weeks = [diff[i : i + 6].mean() for i in range(0, len(diff), 6)]
    rng = np.random.default_rng(seed)
    got = [np.mean(rng.choice(weeks, len(weeks))) for _ in range(rounds)]
    return [float(v) for v in np.percentile(got, [2.5, 97.5])]


def bands(values, days, weekend=False):
    """Mean by week, block and time band, weekdays only. Input is [day, block, hour]."""
    weeks = {}
    for i, day in enumerate(days):
        if (day.weekday() == 5) == weekend:
            weeks.setdefault(day.isocalendar()[:2], []).append(i)
    keep = [w for w, i in sorted(weeks.items()) if len(i) >= (1 if weekend else 4)]
    out = [[values[weeks[w]][:, :, [h - HOURS[0] for h in BANDS[k]]].mean((0, 2)) for k in BANDS] for w in keep]
    return np.array(out).transpose(0, 2, 1), keep  # [week, block, band]


def published(quarter, names):
    """The city's own figure for each block and weekday band, NaN where it has none."""
    get = lambda n, k: (quarter.get((n, "Weekday", k)) or {}).get("occupancy") or np.nan  # noqa: E731
    return np.array([[get(n, k) for k in BANDS] for n in names])


def decisions(tests, truth):
    """How often each forecast puts a block below, inside or above the band correctly."""
    real = place(truth)
    out = {}
    for name, occ in tests.items():
        ok = ~np.isnan(occ)
        got = place(np.nan_to_num(occ))
        out[name] = {"right": float((got == real)[ok].mean()), "wrong_way": float((got * real == -1)[ok].mean()),
                     "cases": int(ok.sum())}  # fmt: skip
    out["always inside"] = {"right": float((real == 0).mean()), "wrong_way": 0.0, "cases": int(real.size)}
    out["always below"] = {"right": float((real == -1).mean()), "wrong_way": float((real == 1).mean()), "cases": int(real.size)}
    return out


def check(panel, names, quarter):
    """Our paid share in summer against the paid rate the city published in November."""
    x, days = panel[:, (D(2026, 7, 13) - FIRST).days : (D(2026, 9, 30) - FIRST).days + 1], []
    days = [FIRST + dt.timedelta((D(2026, 7, 13) - FIRST).days + i) for i in range(x.shape[1])]
    use = [i for i, d in enumerate(days) if d.weekday() < 5 and fc.open_day(d)]
    ours, theirs = [], []
    for b, n in enumerate(names):
        for k, hours in BANDS.items():
            q = quarter.get((n, "Weekday", k))
            if q and q["paid"] is not None:
                ours.append(x[b][use][:, [h - HOURS[0] for h in hours]].mean())
                theirs.append(q["paid"])
    return {"pairs": len(ours), "correlation": float(np.corrcoef(ours, theirs)[0, 1]), "ours": float(np.mean(ours)),
            "city": float(np.mean(theirs))}  # fmt: skip


def run(folder, out=DATA):
    names, panel, quarters = load(folder)
    x, y, _ = fc.table(panel, FIRST, *FIT)
    tx, ty, _ = fc.table(panel, FIRST, *TUNE)
    tuning = {p: errors(fc.predict(fc.fit(x, y, p), tx), ty)["mae"] for p in PENALTIES}
    penalty = min(tuning, key=tuning.get)
    s = fc.spread(fc.predict(fc.fit(x, y, penalty), tx), ty)  # ranges come from days the model did not see

    before = fc.table(panel, FIRST, FIT[0], TUNE[1])
    ex, ey, days = fc.table(panel, FIRST, *TEST)
    p = fc.predict(fc.fit(before[0], before[1], penalty), ex)
    low, high = fc.bounds(p, s)
    ways = {"parkrate": p} | fc.simple(ex)
    scores = {k: errors(v, ey) for k, v in ways.items()}
    best = min((k for k in ways if k != "parkrate"), key=lambda k: scores[k]["mae"])

    c = curve([quarters["2026-01"], quarters["2026-07"]])  # published before the test starts
    truth, weeks = bands(ey, days)
    occ = {k: occupancy(bands(v, days)[0], c) for k, v in ways.items()}
    stale = published(quarters["2026-07"], names)
    occ["city's July figure"] = np.broadcast_to(stale, truth.shape)
    choice = decisions(occ, occupancy(truth, c))
    settled = [w for w in range(len(weeks)) if weeks[w] <= (2026, 45)]  # before the November rate change

    effects = effect.measure(quarters)
    final_x, final_y, _ = fc.table(panel, FIRST, FIT[0], TEST[1])
    model = fc.fit(final_x, final_y, penalty) | {"names": fc.NAMES, "spread": s, "curve": c,
             "effects": {k: v["effect"] for k, v in effects.items()}}  # fmt: skip
    result = {
        "blocks": len(names), "test": [d.isoformat() for d in TEST], "test_days": len(days), "test_hours": int(ey.size),
        "penalty": penalty, "tuning_mae": tuning, "scores": scores, "best_simple": best,
        "gain_95": gain(p, ways[best], ey), "coverage_80": float(((ey >= low) & (ey <= high)).mean()),
        "mean_paid": float(ey.mean()), "decisions": choice, "weeks": len(weeks),
        "before_november": decisions({k: v[settled] for k, v in occ.items()}, occupancy(truth, c)[settled]),
        "effects": effects, "city_check": check(panel, names, quarters["2026-11"]),
        "by_hour": [{"hour": h, "real": float(ey[..., i].mean()), "forecast": float(p[..., i].mean())} for i, h in enumerate(HOURS)],
    }  # fmt: skip
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "model.json").write_text(json.dumps(model, indent=1) + "\n")
    (out / "results.json").write_text(json.dumps(result, indent=1) + "\n")
    return result
