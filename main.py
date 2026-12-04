"""Rank the Roblox games most likely to break out past 100k visits.

The program takes one snapshot (a JSON object with a "games" list) and
emits a ranked shortlist of at most ten eligible game ids -- eligible
meaning under 25,000 total visits -- ordered by how likely each game
is to reach 100,000 visits over the next 30 days.

How the ranking works, in outline (calibrated against the twelve
public practice snapshots):
  1. Read the week's mood off the big games. Established games
     (25,000+ visits) drift up in viral weeks, sit flat in normal
     weeks, sag in quiet weeks and sag hardest in weeks where nothing
     breaks out. Their median daily log-slope tells us which week we
     are in, and the week sets how much evidence a pick needs.
  2. Tame one-day spikes. A single huge day is capped at three times
     the median nonzero day, because spikes burn out in days and must
     not masquerade as sustained growth.
  3. Fit sustained growth. A log-linear least-squares fit over the
     nonzero days yields a daily growth rate and a fitted level at the
     snapshot. The rate is damped by staying power -- the share of
     visits that became favourites plus the average session length --
     since hollow growth stalls.
  4. Handle fresh launches separately. With four or fewer nonzero
     days there is no slope worth fitting, so a modest assumed daily
     growth (0.06, adjusted for staying power) and the observed mean
     level are used instead.
  5. Project and score. The 30-day future is the closed-form sum of
     the geometric daily series. A game's score is the log of that
     projection divided by the visits it still needs to reach 100k.
     Only games above the week's threshold make the list.
"""

import json
import math
import os
import sys

SPIKE_CAP = 3.0          # winsorize a day at this multiple of the median day
FORECAST_DAYS = 30       # days ahead to project
MAX_SLOPE = 0.18         # fastest daily growth rate we believe
LAUNCH_DAYS = 4          # at most this many nonzero days counts as a launch
LAUNCH_GROWTH = 0.06     # assumed daily growth for a fresh launch
PERSIST_FLOOR = 0.7      # growth kept even with the weakest staying power
PERSIST_QUALITY = 0.3   # extra growth kept per unit of staying power
CUTOFF = {"viral": -0.5, "normal": 0.4, "quiet": 0.2, "none": 1.2}


def _bound(x, lo, hi):
    """Clamp x into [lo, hi]."""
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


def _log_fit(days):
    """Least-squares line through log(daily visits) vs day index.

    Only nonzero days enter the fit. Returns the pair (daily slope,
    fitted log level at the final day index of the series).
    """
    points = []
    for idx, count in enumerate(days):
        if count > 0:
            points.append((idx, math.log(count if count > 1 else 1)))
    if not points:
        return 0.0, 0.0
    if len(points) == 1:
        return 0.0, points[0][1]
    count = len(points)
    mean_x = 0.0
    mean_y = 0.0
    for x, y in points:
        mean_x += x
        mean_y += y
    mean_x /= count
    mean_y /= count
    spread = 0.0
    cross = 0.0
    for x, y in points:
        dx = x - mean_x
        spread += dx * dx
        cross += dx * (y - mean_y)
    slope = cross / spread if spread else 0.0
    final_day = len(days) - 1
    return slope, mean_y + slope * (final_day - mean_x)


def _week_type(games):
    """Which kind of week this snapshot is, from the big games' drift."""
    drifts = []
    for game in games:
        if (game.get("visits") or 0) >= 25000:
            drifts.append(_log_fit(game.get("daily_visits") or [])[0])
    if not drifts:
        return "normal"
    drifts.sort()
    drift = drifts[len(drifts) // 2]
    if drift >= 0.015:
        return "viral"
    if drift >= -0.005:
        return "normal"
    if drift >= -0.018:
        return "quiet"
    return "none"


def _quality(game):
    """Staying power in [-1, 1] from favourites share and session time."""
    total = game.get("visits") or 0
    if total < 1:
        total = 1
    fav_share = (game.get("favorites") or 0) / total
    session = float(game.get("avg_session_min") or 0)
    if session < 1.0:
        session = 1.0
    fav_part = _bound(math.log(max(0.005, fav_share) / 0.05), -1.0, 1.0)
    sess_part = _bound(math.log(session / 13.0), -1.0, 1.0)
    return (fav_part + sess_part) / 2.0


def _future_total(level, growth):
    """Closed-form sum of level * (1 + growth)^t over t = 1..FORECAST_DAYS."""
    if abs(growth) < 1e-12:
        return level * FORECAST_DAYS
    rate = 1.0 + growth
    return level * rate * (rate ** FORECAST_DAYS - 1.0) / growth


def _winsorize(series):
    """Cap each day at SPIKE_CAP times the median nonzero day.

    Returns the pair (nonzero days, capped full series) so callers can
    tell a fresh launch from a series with a slope worth fitting.
    """
    active = [v for v in series if v > 0]
    if not active:
        return [], []
    ordered = sorted(active)
    typical = ordered[len(ordered) // 2]
    return active, [min(v, SPIKE_CAP * typical) for v in series]


def _growth_and_level(series, quality):
    """(fitted level, daily growth) for one game's visit series.

    Fresh launches (four or fewer nonzero days) get a modest assumed
    growth and their mean observed level; longer series get a
    log-linear fit whose slope is damped by staying power.
    """
    active, capped = _winsorize(series)
    if len(active) <= LAUNCH_DAYS:
        growth = LAUNCH_GROWTH * _bound(0.8 + 0.4 * quality, 0.3, 1.3)
        return sum(active) / len(active), growth
    slope, fitted = _log_fit(capped)
    keep = _bound(PERSIST_FLOOR + PERSIST_QUALITY * quality, 0.05, 1.0)
    return math.exp(fitted), _bound(slope, -0.02, MAX_SLOPE) * keep


def _score_game(game):
    """log(projected visits in 30 days / visits still needed for 100k)."""
    series = game.get("daily_visits") or []
    if not [v for v in series if v > 0]:
        return None
    still_needed = 100000 - (game.get("visits") or 0)
    if still_needed <= 0:
        return None
    level, growth = _growth_and_level(series, _quality(game))
    projected = _future_total(level, growth)
    return math.log(max(1.0, projected) / still_needed)


def _ranked_entries(games, cutoff):
    """(score, id) pairs for eligible games clearing the week's bar.

    Sorted best first, ties broken by game id so the order is stable.
    """
    scored = []
    for game in games:
        if (game.get("visits") or 0) >= 25000:
            continue
        score = _score_game(game)
        if score is not None and score > cutoff:
            scored.append((score, str(game.get("id"))))
    scored.sort(key=lambda entry: (-entry[0], entry[1]))
    return scored


def pick(snapshot):
    """Rank the eligible games of one snapshot, best first, at most 10."""
    games = snapshot.get("games") or []
    cutoff = CUTOFF[_week_type(games)]
    return [gid for _, gid in _ranked_entries(games, cutoff)[:10]]


def _save(path, ranked):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"ranked": ranked}))
    os.chmod(path, 0o644)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    in_dir = "/input"
    cases = []
    if os.path.isdir(in_dir):
        cases = sorted(name for name in os.listdir(in_dir)
                       if name.endswith(".in"))
    if cases:
        os.makedirs(out_dir, exist_ok=True)
        for name in cases:
            with open(os.path.join(in_dir, name), encoding="utf-8") as handle:
                snapshot = json.load(handle)
            _save(os.path.join(out_dir, name[:-3] + ".out"), pick(snapshot))
        return 0
    payload = sys.stdin.read()
    ranked = pick(json.loads(payload)) if payload.strip() else []
    sys.stdout.write(json.dumps({"ranked": ranked}) + "\n")
    if os.environ.get("MAKEFUN_OUTPUT_DIR"):
        os.makedirs(out_dir, exist_ok=True)
        _save(os.path.join(out_dir, "entry.txt"), ranked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
