"""Next week's forecast and rate step for every sampled block."""

import csv
import datetime as dt

import numpy as np

from . import forecast as fc
from .panel import BANDS, HOURS
from .recommend import after, occupancy, place, step

SAY = {-1: "below", 0: "inside", 1: "above"}


def plan(names, panel, quarters, model, first, monday):
    """One row per block and weekday band for the week starting on `monday`."""
    if monday.weekday() != 0:
        raise ValueError(f"{monday} is not a Monday")
    start = (monday - first).days
    # The Friday of the week needs payments up to the Friday before it.
    if start < fc.HISTORY or start + 4 - fc.AHEAD >= panel.shape[1]:
        good = first + dt.timedelta(fc.HISTORY), first + dt.timedelta(panel.shape[1] + 1 - fc.AHEAD + 2)
        raise ValueError(f"no forecast for {monday}: pick a Monday from {good[0]} to {good[1]}")
    seen = fc.blank_closed(panel, first)
    seen = np.concatenate([seen, np.full((seen.shape[0], 7, seen.shape[2]), np.nan)], axis=1)
    week = [monday + dt.timedelta(i) for i in range(5) if fc.open_day(monday + dt.timedelta(i))]
    if not week:
        raise ValueError(f"meters do not run in the week of {monday}")
    paid = np.mean([fc.predict(model, fc.inputs(seen, (d - first).days, d.weekday())) for d in week], axis=0)
    rate = quarters[max(quarters)]
    rows = []
    for b, name in enumerate(names):
        for k, hours in BANDS.items():
            now = rate.get((name, "Weekday", k))
            if now is None:
                continue
            share = float(paid[b, [h - HOURS[0] for h in hours]].mean())
            occ = float(occupancy(share, model["curve"]))
            change = step(occ, now["new"])
            rows.append({"block": name, "hours": f"{hours[0]}:00-{hours[-1] + 1}:00", "rate": now["new"], "paid": share,
                         "occupancy": occ, "band": SAY[int(place(occ))], "step": change,
                         "after": after(occ, change, model["effects"])})  # fmt: skip
    return rows


def write(rows, handle):
    w = csv.writer(handle)
    w.writerow(["block", "hours", "rate now", "paid share", "occupancy", "band", "step", "occupancy after step"])
    for r in rows:
        w.writerow([r["block"], r["hours"], f"{r['rate']:.2f}", f"{r['paid']:.3f}", f"{r['occupancy']:.3f}", r["band"],
                    f"{r['step']:+.2f}", f"{r['after']:.3f}"])  # fmt: skip
