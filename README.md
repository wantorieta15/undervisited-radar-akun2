# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun](https://make.fun/badge.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry by **wantorieta15** for the $500 Make Fun bounty
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4).

## What it does

`main.py` (pure Python stdlib) reads one JSON snapshot of Roblox game
records from `/input/<id>.in` and writes a ranked shortlist of at most
10 game ids to `/output/<id>.out`: the games under 25,000 total visits
most likely to pass 100,000 visits within the following 30 days.

## Method

1. **Week kind first.** The median log-slope of the established games
   (visits ≥ 25,000) separates viral weeks (drift ≥ +0.015) from normal
   (~0), quiet (~−0.01) and no-breakout weeks (≤ −0.022). The week kind
   sets the inclusion threshold: a no-breakout week needs overwhelming
   evidence for any pick, a viral week takes a full list of 10.
2. **Spike-proofing.** Each game's daily visits are winsorized at 3×
   the median of its nonzero days, so one viral spike day cannot carry
   the score — spikes fade within days.
3. **Sustained growth.** A log-linear fit over the nonzero days gives
   the daily growth rate and fitted level. Growth is damped by staying
   power (favourites share and session length), which separates steady
   growers from hollow growth that stops.
4. **New launches.** Games with 4 or fewer nonzero days get a modest
   assumed growth (0.06/day, quality-adjusted) instead of their launch
   ramp slope, and their mean observed level.
5. **Projection.** The 30-day future is projected with that growth and
   scored as log(projected future / visits still needed for 100,000).
   Only games above the week threshold are listed.

## Local results (public practice snapshots)

Scored with the kit's own checker on all 13 dev cases: **100/100
points, 13/13 passed** (12 practice snapshots at bar 0.4 plus the
worked example), mean DCG 0.737; the three no-breakout weeks correctly
return an empty list.

## Run

```sh
python3 main.py   # reads /input/*.in, writes /output/*.out
```
