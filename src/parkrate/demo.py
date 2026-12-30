"""Show the recorded test results and price one made-up block, offline."""

import json
from pathlib import Path

from .recommend import after, occupancy, place, step
from .train import DATA

MADE_UP = {"spaces": 20, "paid": 0.65, "rate": 3.0}  # not a real block; the page starts from it


def run(out="demo/index.html"):
    r = json.loads((DATA / "results.json").read_text())
    m = json.loads((DATA / "model.json").read_text())
    data = {"r": r, "curve": m["curve"], "effects": m["effects"], "start": MADE_UP}
    page = (DATA / "page.html").read_text().replace("/*DATA*/null", json.dumps(data).replace("</", "<\\/"))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    return summary(r, m)


def summary(r, m):
    lines = [
        "Recorded results of the held-out test (not recomputed here).",
        f"{r['blocks']} San Francisco blocks, {r['test_hours']:,} block-hours, {r['test'][0]} to {r['test'][1]}, one week ahead.", "",
        f"{'forecast':<30}{'average miss':>14}{'share of paid time':>20}",
    ]  # fmt: skip
    for name, s in r["scores"].items():
        lines.append(f"{name:<30}{100 * s['mae']:>7.2f} points{s['wmape']:>19.1%} ")
    e = r["effects"]
    lines += ["", "Measured effect of a 25 cent step on occupancy, in points:"]
    for name in ("raise", "cut"):
        low, high = e[name]["interval"]
        lines.append(f"  {name:<6}{100 * e[name]['effect']:+.1f} (95% interval {100 * low:+.1f} to {100 * high:+.1f})")
    lines += ["", "Scored now: made-up blocks at $3.00 an hour."]
    for paid in (0.15, 0.45, MADE_UP["paid"]):
        occ = float(occupancy(paid, m["curve"]))
        s = step(occ, 3.0)
        side = {-1: "below", 0: "inside", 1: "above"}[int(place(occ))]
        lines.append(f"  {paid:.0%} of spaces paid: about {occ:.0%} full, {side} the band, step {s:+.2f}, then about {after(occ, s, m['effects']):.0%}")
    return "\n".join(lines)
