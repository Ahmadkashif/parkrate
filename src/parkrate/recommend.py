"""From a forecast of paid spaces to a rate step, under the city's own band."""

import numpy as np

LOW, HIGH, STEP = 0.60, 0.80, 0.25


def curve(quarters):
    """The city turns the paid share into occupancy, since some drivers do not pay. This reads
    its typical conversion off published files that give both: the median by paid share."""
    pairs = np.array([(v["paid"], v["occupancy"]) for q in quarters for v in q.values()
                      if v["paid"] is not None and v["occupancy"] and v["paid"] <= 0.95])  # fmt: skip
    at = np.round(np.arange(0.05, 0.86, 0.1), 2)
    mid = [float(np.median(pairs[np.abs(pairs[:, 0] - a) <= 0.05, 1])) for a in at]
    return {"paid": at.tolist(), "occupancy": np.maximum.accumulate(mid).tolist()}


def occupancy(paid, c):
    """Straight lines between the points, carried on past both ends and capped at 100%."""
    x, y = np.array(c["paid"]), np.array(c["occupancy"])
    paid = np.asarray(paid, float)
    first, last = (y[1] - y[0]) / (x[1] - x[0]), (y[-1] - y[-2]) / (x[-1] - x[-2])
    out = np.interp(paid, x, y) + np.minimum(paid - x[0], 0) * first + np.maximum(paid - x[-1], 0) * last
    return np.clip(out, 0, 1)


def place(occ):
    """-1 below the band, 0 inside, 1 above."""
    occ = np.asarray(occ)
    return np.where(occ >= HIGH, 1, np.where(occ < LOW, -1, 0))


def step(occ, rate, lowest=1.0, highest=14.0):
    """The city's rule: up 25 cents above the band, down 25 cents below it, within the legal range.
    The top rate was $13 from July 2025 and goes up $1 a year (SFMTA resolution, section 402)."""
    change = STEP * int(place(occ))
    return change if lowest <= rate + change <= highest else 0.0


def after(occ, change, effects):
    """Expected occupancy once the step has settled."""
    return float(np.clip(occ + (effects["raise"] if change > 0 else effects["cut"] if change < 0 else 0), 0, 1))


def steps_needed(occ, effects):
    """How many steps the measured effect would need to reach the band, or None if the effect is not a push that way."""
    side = int(place(occ))
    if side == 0:
        return 0
    push = effects["raise"] if side > 0 else effects["cut"]
    gap = HIGH - occ if side > 0 else LOW - occ
    return max(1, int(np.ceil(gap / push - 1e-9))) if gap * push >= 0 and push * side < 0 else None
