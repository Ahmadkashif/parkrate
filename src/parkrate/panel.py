"""Turn meter payments into the share of spaces paid for, per block and hour."""

import csv
import datetime as dt
from pathlib import Path

import numpy as np

HOURS = range(9, 18)  # nearly every meter runs from 9 am to 6 pm, Monday to Saturday
BANDS = {1: (9, 10, 11), 2: (12, 13, 14), 3: (15, 16, 17)}


def moment(text):
    try:
        return dt.datetime.fromisoformat(text)
    except ValueError:
        return None


def minutes(sessions):
    """Paid minutes in each hour of one day for one space. Payments that overlap count once:
    a driver who adds time, or a new driver on time already paid for, takes one space."""
    out, reach = np.zeros(len(HOURS)), HOURS[0] * 60.0
    for start, end in sorted(sessions):
        start = max(start, reach)
        end = min(end, (HOURS[-1] + 1) * 60.0)
        while start < end:
            hour = int(start // 60)
            stop = min(end, (hour + 1) * 60.0)
            out[hour - HOURS[0]] += stop - start
            start = stop
        reach = max(reach, end)
    return out


def build(files, blocks, first, last):
    """Array [block, day, hour] of the share of spaces paid for. `blocks` maps a block to its meters."""
    names = sorted(blocks)
    place = {post: i for i, b in enumerate(names) for post in blocks[b]}
    days = (last - first).days + 1
    paid = np.zeros((len(names), days, len(HOURS)))
    spaces = np.array([len(blocks[b]) for b in names], float)
    skipped = 0
    for path in files:
        held = {}
        with open(Path(path), newline="") as f:
            for r in csv.DictReader(f):
                if r["post_id"] not in place:
                    continue
                a, b = moment(r["session_start_dt"]), moment(r["session_end_dt"])
                if a is None or b is None or b <= a or (b - a).total_seconds() > 86400:
                    skipped += 1
                    continue
                d = (a.date() - first).days
                if 0 <= d < days:
                    end = (b - dt.datetime.combine(a.date(), dt.time())).total_seconds() / 60
                    held.setdefault((r["post_id"], d), []).append((a.hour * 60 + a.minute + a.second / 60, end))
        for (post, d), sessions in held.items():
            paid[place[post], d] += minutes(sessions)
    return names, paid / (60 * spaces[:, None, None]), skipped
