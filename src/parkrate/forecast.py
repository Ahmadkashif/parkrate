"""Forecast the paid share one week ahead for every block and hour."""

import datetime as dt

import numpy as np

from .panel import HOURS

AHEAD = 7
FREE = {dt.date(2026, 1, 1), dt.date(2026, 11, 26), dt.date(2026, 12, 25), dt.date(2027, 1, 1)}  # meters do not run
NAMES = [
    "one week ago", "two weeks ago", "three weeks ago", "four weeks ago", "eight-week average",
    "block average, last week", "block average, last four weeks", "all blocks, last week", "all blocks, last four weeks",
    "same time, all blocks", *(f"{h}:00" for h in HOURS), "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday",
]  # fmt: skip
HISTORY = 56 + AHEAD


def open_day(day):
    return day.weekday() < 6 and day not in FREE


def average(stack):
    """Mean over the days that had meters running. Closed days are NaN."""
    n = np.sum(~np.isnan(stack), axis=0)
    return np.where(n > 0, np.nansum(stack, axis=0) / np.maximum(n, 1), 0.0)


def blank_closed(panel, first):
    out = panel.copy()
    for d in range(panel.shape[1]):
        if not open_day(first + dt.timedelta(d)):
            out[:, d] = np.nan
    return out


def inputs(seen, d, weekday):
    """[block, hour, input] for day `d`. Only days up to d - 7 are read. `seen` has closed days as NaN."""
    same = np.stack([seen[:, d - 7 * k] for k in range(1, 9)])
    typical = average(same)
    lags = [np.where(np.isnan(same[k]), typical, same[k]) for k in range(4)]
    end = d - AHEAD + 1
    week, month = (average(seen[:, end - n : end].transpose(1, 0, 2)) for n in (7, 28))
    b, h = typical.shape
    wide = lambda v: np.broadcast_to(v, (b, h))  # noqa: E731
    columns = [
        *lags, typical, wide(week.mean(1, keepdims=True)), wide(month.mean(1, keepdims=True)),
        wide(week.mean()), wide(month.mean()), wide(lags[0].mean(0)),
        *(wide((np.arange(h) == i).astype(float)) for i in range(h)),
        *(wide(np.float64(weekday == i)) for i in range(6)),
    ]  # fmt: skip
    return np.stack(columns, axis=2)


def table(panel, first, start, end):
    """Inputs and outcomes for every open day from start to end."""
    seen, x, y, at = blank_closed(panel, first), [], [], []
    for d in range((start - first).days, (end - first).days + 1):
        day = first + dt.timedelta(d)
        if d >= HISTORY and open_day(day):
            x.append(inputs(seen, d, day.weekday()))
            y.append(panel[:, d])
            at.append(day)
    return np.array(x), np.array(y), at  # [day, block, hour, input], [day, block, hour]


def simple(x):
    """Two forecasts anyone could make: last week, and the average of the last four weeks."""
    return {"same hour last week": x[..., 0], "average of last four weeks": x[..., :4].mean(-1)}


def fit(x, y, penalty):
    x, y = x.reshape(-1, x.shape[-1]), y.ravel()
    mean, scale = x.mean(0), x.std(0)
    scale[scale == 0] = 1
    z = (x - mean) / scale
    weight = np.linalg.solve(z.T @ z + penalty * np.eye(z.shape[1]), z.T @ (y - y.mean()))
    return {"bias": float(y.mean()), "mean": mean.tolist(), "scale": scale.tolist(), "weight": weight.tolist()}


def predict(model, x):
    z = (x - np.array(model["mean"])) / np.array(model["scale"])
    return np.clip(model["bias"] + z @ np.array(model["weight"]), 0, 1)


def spread(p, y, low=0.1, high=0.9, groups=10):
    """How far outcomes fall from the forecast, by size of forecast. Used for the 80% range."""
    p, miss = p.ravel(), (y - p).ravel()
    edges = np.quantile(p, np.linspace(0, 1, groups + 1)[1:-1])
    g = np.searchsorted(edges, p, side="right")
    return {"edges": edges.tolist(), "low": [float(np.quantile(miss[g == i], low)) for i in range(groups)],
            "high": [float(np.quantile(miss[g == i], high)) for i in range(groups)]}  # fmt: skip


def bounds(p, s):
    g = np.searchsorted(np.array(s["edges"]), p, side="right")
    return np.clip(p + np.array(s["low"])[g], 0, 1), np.clip(p + np.array(s["high"])[g], 0, 1.5)
