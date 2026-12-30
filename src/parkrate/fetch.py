"""Download the public inputs, slowly and once."""

import csv
import random
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

PORTAL = "https://data.sf.gov/resource/"
AGENT = {"User-Agent": "public-data-client/1.0"}
# File numbers on https://www.sfmta.com/notices/citywide-meter-rate-adjustments
RATE_FILES = {"2024-07": 40110, "2024-10": 40945, "2025-01": 41451, "2025-04": 42024, "2025-10": 43724,
              "2026-01": 44211, "2026-04": 44935, "2026-07": 45406, "2026-11": 50468}  # fmt: skip
METERS = "post_id,street_name,street_num,active_meter_flag,meter_type,cap_color,jurisdiction,on_offstreet_type,analysis_neighborhood"
PAYMENTS = "post_id,street_block,session_start_dt,session_end_dt"
MIN_SPACES, SAMPLE, SEED, BATCH, LIMIT = 8, 150, 34, 25, 400_000


def get(url, path):
    if path.exists():
        return
    part = path.with_suffix(".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=300) as r, open(part, "wb") as f:
        while chunk := r.read(1 << 16):
            f.write(chunk)
    part.rename(path)
    time.sleep(1.5)  # the portal asks for at least one second between requests


def query(dataset, **params):
    return f"{PORTAL}{dataset}.csv?" + urllib.parse.urlencode({f"${k}": v for k, v in params.items()})


def spaces(path):
    """{street block: [post ids]} for blocks where every general meter covers a single space."""
    posts, other = defaultdict(list), Counter()
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if not r["street_num"] or r["jurisdiction"] != "SFMTA" or r["on_offstreet_type"] != "ON":
                continue
            if r["cap_color"] not in ("Grey", "Green") or r["active_meter_flag"] not in "MTP":
                continue
            block = f"{r['street_name']} {int(float(r['street_num'])) // 100 * 100}"
            if r["meter_type"] == "SS" and r["active_meter_flag"] == "M":
                posts[block].append(r["post_id"])
            else:
                other[block] += 1
    return {b: sorted(set(p)) for b, p in posts.items() if not other[b]}


def choose(blocks, latest_rates):
    """A seeded random sample of blocks the city had enough payments to rate."""
    rated = {k[0] for k, v in latest_rates.items() if v["occupancy"] and k[1] == "Weekday" and k[2] == 2}
    pool = sorted(b for b, p in blocks.items() if len(p) >= MIN_SPACES and b in rated)
    return sorted(random.Random(SEED).sample(pool, min(SAMPLE, len(pool)))), len(pool)


def months(first, last):
    y, m = map(int, first.split("-"))
    while f"{y}-{m:02}" <= last:
        n = (y + m // 12, m % 12 + 1)
        yield f"{y}-{m:02}", f"{n[0]}-{n[1]:02}"
        y, m = n


def run(folder, first="2026-01", last="2026-12"):
    from . import rates

    folder = Path(folder)
    for sub in ("rates", "payments"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    for name, number in RATE_FILES.items():
        get(f"https://www.sfmta.com/media/{number}/download?inline", folder / "rates" / f"{name}.csv")
    get(query("8vzz-qzz9", select=METERS, limit=60000), folder / "meters.csv")
    chosen, pool = choose(spaces(folder / "meters.csv"), rates.read(folder / "rates" / f"{max(RATE_FILES)}.csv"))
    print(f"{len(chosen)} blocks sampled from {pool}")
    for month, after in months(first, last):
        for i in range(0, len(chosen), BATCH):
            names = ",".join("'" + b.replace("'", "''") + "'" for b in chosen[i : i + BATCH])
            where = f"street_block in({names}) AND session_start_dt>='{month}-01' AND session_start_dt<'{after}-01'"
            path = folder / "payments" / f"{month}_{i // BATCH}.csv"
            get(query("imvp-dq3v", select=PAYMENTS, where=where, limit=LIMIT), path)
            print(month, i // BATCH, path.stat().st_size, flush=True)
