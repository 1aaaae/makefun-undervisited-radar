# Undervisited Radar entry

`main.py` reads a snapshot JSON file and writes `{"ranked":[...]}` with at most
10 eligible game ids (visits under 25,000) predicted to pass 100,000 visits
within 30 days.

Run with explicit paths:

```sh
python3 main.py input.json output.json
```

With no arguments it reads `input.json` and writes `output.json` in the
working directory; in the grader layout it reads `/input/<id>.in` and writes
`/output/<id>.out`.

The ranking projects each eligible game's next 30 days from its recent daily
level and log-growth slope, discounted for one-day spikes and post-peak fades,
with favorites rate and session length as staying-power signals. The platform
drift of the whole snapshot sets how strict the pick threshold is, so weak
weeks return few or no picks.

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/1aaaae/makefun-undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/1aaaae/makefun-undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
