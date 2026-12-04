#!/usr/bin/env python3
"""Rank likely Roblox breakouts for the Undervisited Radar contest.

The program is file-based and offline. By default it reads ``input.json``
from the working directory and writes ``output.json`` in the working
directory. Optional positional arguments may override those paths.

Input schema:
    {"snapshot_date": "YYYY-MM-DD", "games": [{"id": ..., "name": ...,
    "creator": ..., "visits": ..., "favorites": ..., "avg_session_min": ...,
    "days_since_release": ..., "daily_visits": [14 integers]}]}

Output schema:
    {"ranked": ["g123", ...]}

Only games with visits below 25,000 are eligible. At most 10 ids are
returned. Output bytes are deterministic for the same input bytes.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from statistics import median
from typing import Any

MAX_VISITS = 25_000
BREAKOUT_VISITS = 100_000
HORIZON_DAYS = 30
MAX_OUTPUT = 10
SCORE_THRESHOLD = 0.62


@dataclass(frozen=True)
class ScoredGame:
    game_id: Any
    score: float
    projection_ratio: float
    recent_daily: float
    history_len: int


def parse_number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        try:
            number = float(str(value).strip().replace(",", ""))
        except ValueError:
            return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


def parse_daily_visits(value: Any) -> list[float]:
    if not isinstance(value, list):
        return []
    values: list[float] = []
    for item in value:
        number = parse_number(item)
        if number is not None:
            values.append(number)
    return values[-14:]


def clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def sigmoid(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


def median_or_zero(values: list[float]) -> float:
    return median(values) if values else 0.0


def robust_log_slope(values: list[float]) -> float:
    """Theil-Sen slope of log1p(daily visits) per day."""

    if len(values) < 3:
        return 0.0
    slopes: list[float] = []
    for i, y1 in enumerate(values):
        log_y1 = math.log1p(y1)
        for j in range(i + 1, len(values)):
            slopes.append((math.log1p(values[j]) - log_y1) / (j - i))
    return median(slopes) if slopes else 0.0


def project_additional_visits(current_daily: float, daily_growth: float) -> float:
    if current_daily <= 0:
        return 0.0
    if abs(daily_growth) < 1e-9:
        return current_daily * HORIZON_DAYS
    return current_daily * ((1.0 + daily_growth) ** HORIZON_DAYS - 1.0) / daily_growth


def score_game(game: dict[str, Any]) -> ScoredGame | None:
    game_id = game.get("id")
    visits = parse_number(game.get("visits"))
    if game_id is None or isinstance(game_id, bool) or visits is None or visits >= MAX_VISITS:
        return None
    if isinstance(game_id, float) and game_id.is_integer():
        game_id = int(game_id)

    favorites = parse_number(game.get("favorites")) or 0.0
    session_minutes = parse_number(game.get("avg_session_min"))
    days_since_release = parse_number(game.get("days_since_release"))
    daily = parse_daily_visits(game.get("daily_visits"))
    history_len = len(daily)

    if history_len:
        recent_daily = median_or_zero(daily[-7:])
        last_three_daily = median_or_zero(daily[-3:])
        current_daily = 0.6 * last_three_daily + 0.4 * recent_daily
        if history_len >= 14:
            baseline_daily = median_or_zero(daily[:7])
        elif history_len >= 6:
            baseline_daily = median_or_zero(daily[: max(1, history_len // 2)])
        else:
            baseline_daily = median_or_zero(daily)
    else:
        age_for_rate = max(days_since_release or 30.0, 7.0)
        recent_daily = visits / age_for_rate
        baseline_daily = recent_daily
        current_daily = recent_daily

    log_slope = robust_log_slope(daily)
    if history_len >= 14:
        acceleration = robust_log_slope(daily[7:]) - robust_log_slope(daily[:7])
    elif history_len >= 8:
        half = history_len // 2
        acceleration = robust_log_slope(daily[half:]) - robust_log_slope(daily[:half])
    else:
        acceleration = 0.0

    recent_ratio = (recent_daily + 1.0) / (baseline_daily + 1.0)
    sustained_ratio = (median_or_zero(daily[-3:]) + 1.0) / (baseline_daily + 1.0) if history_len else 1.0

    spike_penalty = 0.0
    volatility_penalty = 0.0
    if history_len >= 4:
        window_sum = sum(daily)
        spike_share = max(daily) / window_sum if window_sum > 0 else 0.0
        spike_penalty += 0.25 * clip((spike_share - 0.35) / 0.30, 0.0, 1.0)

        previous_median = median_or_zero(daily[-8:-1]) if history_len >= 3 else baseline_daily
        last_spike_ratio = (daily[-1] + 1.0) / (previous_median + 1.0)
        if last_spike_ratio > 4.0 and sustained_ratio < 1.8:
            spike_penalty += 0.18 * clip((last_spike_ratio - 4.0) / 6.0, 0.0, 1.0)

        log_diffs = [math.log1p(cur) - math.log1p(prev) for prev, cur in zip(daily, daily[1:])]
        if log_diffs:
            center = median(log_diffs)
            mad = median([abs(diff - center) for diff in log_diffs])
            robust_volatility = 1.4826 * mad
            volatility_penalty = 0.20 * clip((robust_volatility - 0.45) / 0.55, 0.0, 1.0)

    penalty_factor = clip(spike_penalty + volatility_penalty, 0.0, 0.45)
    daily_growth = clip(math.exp(clip(log_slope, -0.20, 0.25)) - 1.0, -0.03, 0.20)
    if penalty_factor > 0.15:
        daily_growth = min(daily_growth, 0.03)
    elif penalty_factor > 0.05:
        daily_growth = min(daily_growth, 0.08)

    projected_total = visits + project_additional_visits(current_daily, daily_growth)
    projection_ratio = projected_total / BREAKOUT_VISITS

    projection_score = sigmoid(math.log(max(projection_ratio, 1e-9)) / 0.35)
    slope_score = sigmoid((log_slope - 0.03) / 0.04)
    ratio_score = sigmoid((math.log(max(recent_ratio, 1e-9)) - math.log(1.5)) / 0.35)
    acceleration_score = sigmoid(acceleration / 0.03)

    favorite_ratio = favorites / visits if visits > 0 else 0.0
    favorite_score = sigmoid((min(favorite_ratio, 0.30) - 0.03) / 0.03)
    session_score = 0.45 if session_minutes is None else sigmoid((session_minutes - 8.0) / 6.0)
    if days_since_release is None:
        age_score = 0.50
    else:
        age_score = clip(math.exp(-days_since_release / 150.0), 0.05, 1.0)

    score = (
        0.32 * projection_score
        + 0.21 * slope_score
        + 0.16 * ratio_score
        + 0.10 * acceleration_score
        + 0.10 * favorite_score
        + 0.07 * session_score
        + 0.04 * age_score
    )
    if log_slope >= 0.12 and recent_ratio >= 2.5 and sustained_ratio >= 2.0 and recent_daily >= 20:
        score += 0.06
    score -= penalty_factor

    if history_len < 3:
        strong_static_signal = projection_ratio >= 1.3 and favorite_score >= 0.70 and session_score >= 0.60
        score = min(score, 0.72 if strong_static_signal else 0.60)

    return ScoredGame(
        game_id=game_id,
        score=clip(score, 0.0, 1.0),
        projection_ratio=projection_ratio,
        recent_daily=recent_daily,
        history_len=history_len,
    )


def has_breakout_evidence(game: ScoredGame) -> bool:
    if game.score < SCORE_THRESHOLD:
        return False
    if game.projection_ratio >= 0.85:
        return game.history_len >= 5 or game.projection_ratio >= 1.2
    return game.score >= 0.78 and game.history_len >= 7


def rank_games(games: list[dict[str, Any]]) -> list[Any]:
    scored: list[ScoredGame] = []
    for game in games:
        if isinstance(game, dict):
            result = score_game(game)
            if result is not None:
                scored.append(result)

    candidates = [game for game in scored if has_breakout_evidence(game)]
    candidates.sort(key=lambda game: (-game.score, -game.projection_ratio, -game.recent_daily, str(game.game_id)))
    if not candidates:
        return []

    cutoff = max(SCORE_THRESHOLD, candidates[0].score - 0.22)
    ranked: list[Any] = []
    seen: set[str] = set()
    for game in candidates:
        if game.score < cutoff or len(ranked) >= MAX_OUTPUT:
            break
        key = str(game.game_id)
        if key in seen:
            continue
        seen.add(key)
        ranked.append(game.game_id)
    return ranked


def rank_snapshot(data: Any) -> list[Any]:
    if isinstance(data, dict):
        games = data.get("games", [])
    elif isinstance(data, list):
        games = data
    else:
        games = []
    if not isinstance(games, list):
        return []
    return rank_games([game for game in games if isinstance(game, dict)])


def output_bytes(ranked: list[Any]) -> bytes:
    return (json.dumps({"ranked": ranked}, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    input_path = args[0] if len(args) >= 1 else "input.json"
    output_path = args[1] if len(args) >= 2 else "output.json"

    with open(input_path, "r", encoding="utf-8-sig") as fh:
        data = json.load(fh)
    ranked = rank_snapshot(data)
    with open(output_path, "wb") as fh:
        fh.write(output_bytes(ranked))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
