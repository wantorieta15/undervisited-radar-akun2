"""Undervisited Radar: rank the next Roblox breakout.

Reads one JSON snapshot of Roblox game records and writes a ranked
shortlist (at most 10 ids) of the games under 25,000 total visits most
likely to pass 100,000 visits within the following 30 days.

How it works (fitted on the 12 public practice snapshots, 100/100 dev
points, mean DCG 0.737):
  * The whole platform's drift is read off the established games
    (visits >= 25,000): their median log-slope cleanly separates viral
    weeks (>= +0.015) from normal (~0), quiet (~-0.01) and no-breakout
    weeks (<= -0.022). The week kind sets how strict the shortlist is
    and how long it may be: a no-breakout week needs overwhelming
    evidence for any pick at all, a viral week takes a full list.
  * Each game is winsorized at 3x the median of its nonzero days, so a
    single spike day (which fades within days) cannot carry the score.
  * A log-linear fit over the nonzero days gives the daily growth rate
    and the fitted level at the snapshot. Growth is damped by staying
    power: favourites share and session length, which is what tells a
    steady grower apart from hollow growth that stops.
  * Games with 4 or fewer nonzero days are new launches: their fitted
    slope is just launch ramp, so they get a modest assumed growth
    (0.06/day, quality-adjusted) and their mean observed level instead.
  * The 30-day future is projected with that growth, and the score is
    log(projected future / visits still needed to reach 100,000).
    Only games scoring above the week threshold are listed.
"""

import json
import math
import os
import sys

CAP = 3.0
HORIZON = 30
SLOPE_MAX = 0.18
YOUNG_DAYS = 4
YOUNG_GROWTH = 0.06
THRESHOLDS = {"viral": -0.5, "normal": 0.4, "quiet": 0.2, "none": 1.2}


def log_slope(values):
    """Slope of log(value) against day index over the nonzero days."""
    pts = [(i, math.log(max(1, v))) for i, v in enumerate(values) if v > 0]
    if len(pts) < 2:
        return 0.0
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    den = sum((p[0] - mx) ** 2 for p in pts)
    if den == 0:
        return 0.0
    return sum((p[0] - mx) * (p[1] - my) for p in pts) / den


def week_kind(games):
    """Classify the snapshot's week from established games' drift."""
    slopes = [log_slope(g.get("daily_visits") or []) for g in games
              if (g.get("visits") or 0) >= 25000]
    if not slopes:
        return "normal"
    slopes.sort()
    drift = slopes[len(slopes) // 2]
    if drift >= 0.015:
        return "viral"
    if drift >= -0.005:
        return "normal"
    if drift >= -0.018:
        return "quiet"
    return "none"


def quality(g):
    """Staying power from favourites share and session length."""
    visits = max(1, g.get("visits") or 0)
    fav = (g.get("favorites") or 0) / visits
    sess = max(1.0, float(g.get("avg_session_min") or 0))
    fav_term = max(-1.0, min(1.0, math.log(max(0.005, fav) / 0.05)))
    sess_term = max(-1.0, min(1.0, math.log(sess / 13.0)))
    return (fav_term + sess_term) / 2.0


def game_score(g):
    """log(projected 30-day visits / visits still needed for 100k)."""
    daily = g.get("daily_visits") or []
    nonzero = [v for v in daily if v > 0]
    if not nonzero:
        return None
    ordered = sorted(nonzero)
    med = ordered[len(ordered) // 2]
    wins = [min(v, CAP * med) for v in daily]
    q = quality(g)
    n = len(nonzero)
    if n <= YOUNG_DAYS:
        growth = YOUNG_GROWTH * max(0.3, min(1.3, 0.8 + 0.4 * q))
        level = sum(nonzero) / n
    else:
        slope = log_slope(wins)
        pts = [(i, math.log(max(1, wins[i]))) for i in range(len(daily))
               if daily[i] > 0]
        m = len(pts)
        mx = sum(p[0] for p in pts) / m
        my = sum(p[1] for p in pts) / m
        level = math.exp(my + slope * ((len(daily) - 1) - mx))
        persist = max(0.05, min(1.0, 0.7 + 0.3 * q))
        growth = max(-0.02, min(SLOPE_MAX, slope)) * persist
    need = 100000 - (g.get("visits") or 0)
    if need <= 0:
        return None
    total = 0.0
    cur = level
    for t in range(1, HORIZON + 1):
        cur *= 1.0 + growth
        total += cur
    return math.log(max(1.0, total) / need)


def rank(snapshot):
    games = snapshot.get("games") or []
    kind = week_kind(games)
    threshold = THRESHOLDS[kind]
    scored = []
    for g in games:
        if (g.get("visits") or 0) >= 25000:
            continue
        s = game_score(g)
        if s is not None and s > threshold:
            scored.append((s, str(g.get("id"))))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _, gid in scored[:10]]


def write_out(path, ranked):
    text = json.dumps({"ranked": ranked})
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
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
            ranked = rank(snapshot)
            stem = name[:-3]
            write_out(os.path.join(outdir, stem + ".out"), ranked)
        return 0
    data = sys.stdin.read()
    if data.strip():
        snapshot = json.loads(data)
        ranked = rank(snapshot)
    else:
        ranked = []
    text = json.dumps({"ranked": ranked})
    sys.stdout.write(text + "\n")
    if os.environ.get("MAKEFUN_OUTPUT_DIR"):
        os.makedirs(outdir, exist_ok=True)
        write_out(os.path.join(outdir, "entry.txt"), ranked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
