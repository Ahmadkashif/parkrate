"""What a 25 cent step does to occupancy, measured at the city's own cut-offs.

The city raises the rate when occupancy is above 80% and cuts it below 60%. A block at 81%
and one at 79% are nearly the same, but only one gets the step. Comparing the two in the
next published file separates the effect of the step from everything else that changed."""

import numpy as np

EDGES = {"raise": (0.80, 0.25), "cut": (0.60, -0.25)}
WIDTH = 0.10
LOWEST = 1.25  # dollars an hour; below this a cut would hit the city's minimum
BROKEN = ("2025-04", "2025-10")  # rates were also changed citywide between these two files


def pairs(quarters):
    """One row per block, day type and band for each pair of files in a row."""
    names, rows = sorted(quarters), []
    for i, (a, b) in enumerate(zip(names, names[1:], strict=False)):
        if (a, b) == BROKEN:
            continue
        for key in sorted(set(quarters[a]) & set(quarters[b])):
            now, then = quarters[a][key], quarters[b][key]
            # Without a reading, or if the next file starts from another rate, there is nothing to compare.
            if not now["occupancy"] or not then["occupancy"] or abs(now["new"] - then["old"]) > 0.01:
                continue
            rows.append((key[0], i, now["occupancy"], round(now["new"] - now["old"], 2), then["occupancy"], now["old"]))
    return rows


def near(rows, edge, step, width=WIDTH):
    """Blocks within `width` of the cut-off that did what the rule says. Blocks held back by the
    minimum rate or by too few payments are left out, and so are rates already near the minimum."""
    past = lambda r: r[2] >= edge - 1e-6 if step > 0 else r[2] < edge - 1e-6  # noqa: E731
    return [r for r in rows if abs(r[2] - edge) <= width and r[5] >= LOWEST and r[3] == (step if past(r) else 0)]


def design(rows, edge, step):
    got = np.array([float(r[3] == step) for r in rows])
    gap = np.array([r[2] - edge for r in rows])
    quarter = np.array([r[1] for r in rows])
    x = np.column_stack([got, gap, gap * got, *(quarter == q for q in np.unique(quarter))]).astype(float)
    return x, np.array([r[4] - r[2] for r in rows])


def median_fit(x, y, weight=None, rounds=30):
    """Median regression by reweighted least squares. A median is used because some blocks
    jump by 30 points or more when the city changes how it estimates them."""
    weight = np.ones(len(y)) if weight is None else weight
    w = weight
    for _ in range(rounds):
        xw = x * w[:, None]
        beta = np.linalg.solve(xw.T @ x + 1e-9 * np.eye(x.shape[1]), xw.T @ y)
        w = weight / np.maximum(np.abs(y - x @ beta), 0.002)
    return beta


def estimate(rows, edge, step):
    """Change in typical occupancy caused by the step: separate slopes on each side, one level per quarter."""
    return float(median_fit(*design(rows, edge, step))[0])


def interval(rows, edge, step, rounds=200, seed=34):
    """95% interval. Whole blocks are resampled, because one block gives many rows."""
    x, y = design(rows, edge, step)
    names, block = np.unique([r[0] for r in rows], return_inverse=True)
    rng = np.random.default_rng(seed)
    got = []
    for _ in range(rounds):
        times = np.bincount(rng.integers(0, len(names), len(names)), minlength=len(names))
        got.append(median_fit(x, y, times[block].astype(float))[0])
    return [float(v) for v in np.percentile(got, [2.5, 97.5])]


def measure(quarters, width=WIDTH):
    rows, out = pairs(quarters), {}
    for name, (edge, step) in EDGES.items():
        use = near(rows, edge, step, width)
        out[name] = {"effect": estimate(use, edge, step), "interval": interval(use, edge, step),
                     "stepped": sum(r[3] == step for r in use), "unchanged": sum(r[3] == 0 for r in use)}  # fmt: skip
    return out
