"""Read the city's quarterly rate change files, whose layout keeps changing."""

import csv
import re
from pathlib import Path

NAMES = {
    "street": ["Street Block", "STREET_BLOCK"], "block": ["Block ID", "BLOCK_ID"],
    "long_street": ["Street Name"], "from": ["From Address Number"],
    "class": ["Meter Class", "METER_CLASS"], "day": ["Day Type", "Date Type", "DATE_TYPE"],
    "band": ["Time Band", "Time Band ID", "TIME_BAND_ID"],
    "old": ["Prior Rate", "LAST_RATE", "Rate"], "new": ["Final Rate", "FINAL_RATE"],
    "step": ["Final Rate Suggestion"], "occupancy": ["Occupancy %", "Occupancy Percent", "Occupancy", "OCCUPANCY_PCT"],
    "paid": ["Payment Rate", "PMT_RATE"],
}  # fmt: skip
BANDS = {"open-noon": 1, "noon-3pm": 2, "3pm-6pm": 3, "6pm-close": 4,
         "1": 1, "2": 2, "3": 3, "4": 4, "time band 1": 1, "time band 2": 2, "time band 3": 3, "time band 4": 4}  # fmt: skip


def number(text):
    """'$0.25' -> 0.25, '($0.25)' -> -0.25, '58%' -> 58, '' -> None."""
    t = str(text or "").strip()
    sign = -1 if t.startswith(("(", "-")) else 1
    t = re.sub(r"[^\d.]", "", t)
    return sign * float(t) if t and t != "." else None


def share(text, fractions):
    v = number(text)
    return None if v is None else v if fractions else v / 100


def street(row):
    """'1300 - 1399 08TH AVE' with 1300 -> '08TH AVE 1300', the name used in the payment records."""
    if row.get("street"):
        return row["street"].strip()
    name = re.sub(r"^[\s\d]*-\s*\d*\s*", "", row.get("long_street") or "").strip()
    first = number(row.get("from"))
    return f"{name} {int(first // 100 * 100)}" if name and first is not None else None


def read(path):
    """{(street block, day type, time band): {old, new, occupancy, paid}} for general meters."""
    with open(Path(path), newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    head = [c.strip() for c in rows[0]]
    at = {k: next((head.index(n) for n in names if n in head), None) for k, names in NAMES.items()}
    if at["class"] is None or at["occupancy"] is None or at["old"] is None:
        raise ValueError(f"{path}: not a rate change file")
    get = lambda r, k: r[at[k]].strip() if at[k] is not None and at[k] < len(r) else ""  # noqa: E731
    fractions = max((abs(number(get(r, "occupancy")) or 0) for r in rows[1:]), default=0) <= 1.5
    out, last = {}, {}
    for r in rows[1:]:
        row = {k: get(r, k) for k in NAMES}
        if at["street"] is None:  # some files print a value only when it changes
            if row["long_street"]:
                last = {k: row[k] for k in ("long_street", "from")}
            else:
                row |= {k: last.get(k, "") for k in ("long_street", "from")}
        for k in ("class", "day"):
            row[k] = last[k] = row[k] or last.get(k, "")
        band, name = BANDS.get(row["band"].lower()), street(row)
        old = number(row["old"])
        new = old + (number(row["step"]) or 0) if at["step"] is not None and old is not None else number(row["new"])
        if row["class"] != "GMP" or band is None or not name or old is None or new is None:
            continue
        out[name, row["day"], band] = {"old": old, "new": new, "occupancy": share(row["occupancy"], fractions),
                                       "paid": share(row["paid"], fractions)}  # fmt: skip
    return out


def read_all(folder):
    files = sorted(Path(folder).glob("*.csv"))
    if not files:
        raise ValueError(f"no rate change files in {folder}")
    return {f.stem: read(f) for f in files}
