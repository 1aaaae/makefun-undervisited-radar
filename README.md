# Undervisited Radar

Offline Python program for the make.fun contest “Undervisited Radar: Rank the Next Roblox Breakout.”

## Run

```bash
python3 main.py
```

By default the program reads `input.json` and writes `output.json` in the working directory. Optional positional arguments override the paths:

```bash
python3 main.py input.json output.json
```

## Input and output

Input is one JSON snapshot:

```json
{"snapshot_date":"2026-12-04","games":[{"id":"g123","name":"Example","creator":"creator","visits":12000,"favorites":800,"avg_session_min":18,"days_since_release":14,"daily_visits":[120,150,190,240,310,400,520,680,900,1200,1600,2100,2800,3700]}]}
```

Output is deterministic JSON with at most 10 ids:

```json
{"ranked":["g123"]}
```

Only games with `visits < 25000` are eligible.

## Scoring

The scorer estimates whether a game can exceed 100,000 visits within 30 days. It uses robust log-trend slope and acceleration from the 14 daily visit counts, recent-versus-baseline ratio, a 30-day projection, favorites/visits ratio, average session minutes, age since release, and penalties for one-day spikes and unstable volatility. Output length is adaptive: quiet or no-signal snapshots return an empty ranked list rather than a full ranking.

## Tests

```bash
python3 -m unittest -v
```

The tests cover burst, quiet, and no-burst snapshots; the 25,000-visit limit; output schema and deterministic bytes; the 10-id cap; and file-based default and CLI paths.
