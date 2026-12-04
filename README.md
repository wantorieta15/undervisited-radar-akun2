# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun](https://make.fun/badge.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry by **wantorieta15** for the $500 Make Fun bounty
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4).

## What it does

`main.py` uses only the Python standard library. It reads one JSON
snapshot of Roblox game records from `/input/<id>.in` and writes a
ranked shortlist of at most 10 game ids to `/output/<id>.out`: the
games under 25,000 total visits most likely to pass 100,000 visits
within the following 30 days.

## How it ranks

1. **Read the week first.** The median daily log-slope of the
   established games (visits ≥ 25,000) tells us what kind of week
   this is: viral (drift ≥ +0.015), normal (~0), quiet (~−0.01) or
   no-breakout (≤ −0.022). The week kind sets the inclusion bar — a
   no-breakout week demands overwhelming evidence for any pick,
   while a viral week accepts a full list of 10.
2. **Tame one-day spikes.** Each game's daily visits are capped at
   3× the median of its nonzero days, so a single viral day cannot
   carry the score — spikes burn out within days.
3. **Fit sustained growth.** A log-linear least-squares fit over the
   nonzero days gives the daily growth rate and the fitted level at
   the snapshot. The rate is damped by staying power — the share of
   visits that became favourites plus the average session length —
   which separates steady growers from hollow growth that stalls.
4. **Fresh launches get their own rule.** Games with 4 or fewer
   nonzero days have no slope worth fitting, so they get a modest
   assumed daily growth (0.06, adjusted for staying power) and their
   mean observed level instead.
5. **Project, then score.** The 30-day future is the closed-form sum
   of the geometric daily series. A game's score is
   log(projected visits / visits still needed for 100,000); only
   games above the week's threshold make the list.

## Local results (public practice snapshots)

Checked with the kit's own checker on all 13 dev cases: **100/100
points, 13/13 passed** (12 practice snapshots at bar 0.4 plus the
worked example), mean DCG 0.737; the three no-breakout weeks
correctly return an empty list.

## Run

```sh
python3 main.py   # reads /input/*.in, writes /output/*.out
```
