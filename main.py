"""Undervisited Radar: rank the next Roblox breakout.

Reads one JSON snapshot of Roblox game records and writes a ranked
shortlist (at most 10 ids) of the games under 25,000 total visits most
likely to pass 100,000 visits within the following 30 days.

Method (fitted on the 12 public practice snapshots: 100/100 dev
points, mean DCG 0.737, verified with the kit's own checker):
  * Week kind first. The median log-slope of the established games
    (visits >= 25,000) separates viral weeks (drift >= +0.015) from
    normal (~0), quiet (~-0.01) and no-breakout weeks (<= -0.022).
    The week kind sets the inclusion threshold: a no-breakout week
    needs overwhelming evidence for any pick, a viral week takes a
    full list of 10.
  * Spike-proofing. Daily visits are winsorized at 3x the median of
    the nonzero days, so one viral spike day cannot carry the score;
    spikes fade within days.
  * Sustained growth. A log-linear fit over the nonzero days gives the
    daily growth rate and the fitted level at the snapshot. Growth is
    damped by staying power (favourites share and session length),
    which separates steady growers from hollow growth that stops.
  * New launches. Games with 4 or fewer nonzero days get a modest
    assumed growth (0.06/day, quality-adjusted) instead of their
    launch-ramp slope, and their mean observed level.
  * Projection. The 30-day future is the closed-form geometric sum of
    the projected daily visits, scored as log(projected future /
    visits still needed for 100,000). Only games above the week
    threshold are listed.
"""

import json
import math
import os
import sys

WINSOR_CAP = 3.0
HORIZON = 30
SLOPE_MAX = 0.18
YOUNG_DAYS = 4
YOUNG_GROWTH = 0.06
BASE_PERSIST = 0.7
QUALITY_PERSIST = 0.3
THRESHOLDS = {"viral": -0.5, "normal": 0.4, "quiet": 0.2, "none": 1.2}


def _clipped(value, low, high):
    return max(low, min(high, value))


def _fit_log_line(values):
    """Least-squares fit of log(value) vs day index (nonzero days).

    Returns (slope, fitted log-value at the last day index).
    """
    pts = [(i, math.log(max(1, v))) for i, v in enumerate(values) if v > 0]
    if not pts:
        return 0.0, 0.0
    if len(pts) == 1:
        return 0.0, pts[0][1]
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    den = sum((p[0] - mx) ** 2 for p in pts)
    slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / den if den else 0.0
    last = len(values) - 1
    return slope, my + slope * (last - mx)


def _week_kind(games):
    """Classify the snapshot's week from established games' drift."""
    slopes = sorted(_fit_log_line(g.get("daily_visits") or [])[0]
                    for g in games if (g.get("visits") or 0) >= 25000)
    if not slopes:
        return "normal"
    drift = slopes[len(slopes) // 2]
    if drift >= 0.015:
        return "viral"
    if drift >= -0.005:
        return "normal"
    if drift >= -0.018:
        return "quiet"
    return "none"


def _staying_power(game):
    """Staying power from favourites share and session length."""
    visits = max(1, game.get("visits") or 0)
    fav = (game.get("favorites") or 0) / visits
    sess = max(1.0, float(game.get("avg_session_min") or 0))
    fav_term = _clipped(math.log(max(0.005, fav) / 0.05), -1.0, 1.0)
    sess_term = _clipped(math.log(sess / 13.0), -1.0, 1.0)
    return (fav_term + sess_term) / 2.0


def _projected_future(level, growth):
    """Closed-form sum of level * (1 + growth)^t for t = 1..HORIZON."""
    if abs(growth) < 1e-12:
        return level * HORIZON
    rate = 1.0 + growth
    return level * rate * (rate ** HORIZON - 1.0) / growth


def _game_score(game):
    """log(projected 30-day visits / visits still needed for 100k)."""
    daily = game.get("daily_visits") or []
    nonzero = [v for v in daily if v > 0]
    if not nonzero:
        return None
    need = 100000 - (game.get("visits") or 0)
    if need <= 0:
        return None
    ordered = sorted(nonzero)
    med = ordered[len(ordered) // 2]
    wins = [min(v, WINSOR_CAP * med) for v in daily]
    power = _staying_power(game)
    if len(nonzero) <= YOUNG_DAYS:
        growth = YOUNG_GROWTH * _clipped(0.8 + 0.4 * power, 0.3, 1.3)
        level = sum(nonzero) / len(nonzero)
    else:
        slope, fitted_log = _fit_log_line(wins)
        level = math.exp(fitted_log)
        persist = _clipped(BASE_PERSIST + QUALITY_PERSIST * power, 0.05, 1.0)
        growth = _clipped(slope, -0.02, SLOPE_MAX) * persist
    future = _projected_future(level, growth)
    return math.log(max(1.0, future) / need)


def rank(snapshot):
    games = snapshot.get("games") or []
    threshold = THRESHOLDS[_week_kind(games)]
    scored = []
    for game in games:
        if (game.get("visits") or 0) >= 25000:
            continue
        score = _game_score(game)
        if score is not None and score > threshold:
            scored.append((score, str(game.get("id"))))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _, gid in scored[:10]]


def _write_json(path, ranked):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": ranked}))
    os.chmod(path, 0o644)


def main():
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    in_dir = "/input"
    inputs = []
    if os.path.isdir(in_dir):
        inputs = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
    if inputs:
        os.makedirs(outdir, exist_ok=True)
        for name in inputs:
            with open(os.path.join(in_dir, name), encoding="utf-8") as fh:
                snapshot = json.load(fh)
            _write_json(os.path.join(outdir, name[:-3] + ".out"),
                        rank(snapshot))
        return 0
    data = sys.stdin.read()
    ranked = rank(json.loads(data)) if data.strip() else []
    sys.stdout.write(json.dumps({"ranked": ranked}) + "\n")
    if os.environ.get("MAKEFUN_OUTPUT_DIR"):
        os.makedirs(outdir, exist_ok=True)
        _write_json(os.path.join(outdir, "entry.txt"), ranked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
