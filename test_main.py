#!/usr/bin/env python3
"""Tests for the file-based Undervisited Radar entry."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import main

BURST_DAILY = [120, 150, 190, 240, 310, 400, 520, 680, 900, 1200, 1600, 2100, 2800, 3700]


def burst_game(game_id: object = "g101", scale: float = 1.0) -> dict[str, object]:
    daily = [int(round(value * scale)) for value in BURST_DAILY]
    return {
        "id": game_id,
        "name": f"Game {game_id}",
        "creator": "creator",
        "visits": sum(daily),
        "favorites": int(round(900 * scale)),
        "avg_session_min": 18,
        "days_since_release": 14,
        "daily_visits": daily,
    }


def flat_game(game_id: object, visits: int = 5_000, daily: int = 100) -> dict[str, object]:
    return {
        "id": game_id,
        "name": f"Game {game_id}",
        "creator": "creator",
        "visits": visits,
        "favorites": 50,
        "avg_session_min": 5,
        "days_since_release": 60,
        "daily_visits": [daily] * 14,
    }


def snapshot(games: list[dict[str, object]]) -> dict[str, object]:
    return {"snapshot_date": "2026-12-04", "games": games}


class UndervisitedRadarTests(unittest.TestCase):
    def test_burst_ranks_and_limit_excluded(self) -> None:
        at_limit = burst_game("g999")
        at_limit["visits"] = 25_000
        data = snapshot([flat_game("g202"), burst_game("g101"), at_limit])
        self.assertEqual(main.rank_snapshot(data), ["g101"])

    def test_quiet_snapshot_outputs_empty_ranked_list(self) -> None:
        data = snapshot([flat_game(f"g{index}", visits=3_000 + index * 100, daily=80 + index) for index in range(20)])
        self.assertEqual(main.rank_snapshot(data), [])

    def test_no_burst_rejects_flat_and_one_day_spike(self) -> None:
        spike = {
            "id": "spike",
            "name": "Spike",
            "creator": "creator",
            "visits": 6_300,
            "favorites": 500,
            "avg_session_min": 20,
            "days_since_release": 9,
            "daily_visits": [100] * 13 + [5_000],
        }
        moderate_flat = flat_game("moderate", visits=20_000, daily=400)
        moderate_flat["favorites"] = 400
        moderate_flat["avg_session_min"] = 10
        moderate_flat["days_since_release"] = 94
        self.assertEqual(main.rank_snapshot(snapshot([spike, moderate_flat])), [])

    def test_output_schema_max_ten_and_deterministic_bytes(self) -> None:
        games = [burst_game(f"g{100 + index}", scale=1.0 + index * 0.03) for index in range(12)]
        ranked = main.rank_snapshot(snapshot(games))
        self.assertLessEqual(len(ranked), 10)
        payload = main.output_bytes(ranked)
        self.assertEqual(payload, main.output_bytes(ranked))
        decoded = json.loads(payload.decode("utf-8"))
        self.assertEqual(set(decoded), {"ranked"})
        self.assertEqual(decoded["ranked"], ranked)
        self.assertTrue(all(isinstance(game_id, str) for game_id in decoded["ranked"]))

    def test_file_based_default_paths_and_cli_args(self) -> None:
        data = snapshot([burst_game("burst-id"), flat_game("flat-id")])
        script = Path(main.__file__).resolve()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "input.json").write_text(json.dumps(data), encoding="utf-8")
            subprocess.run([sys.executable, str(script)], cwd=tmp_path, check=True)
            default_output = (tmp_path / "output.json").read_bytes()
            self.assertEqual(json.loads(default_output.decode("utf-8")), {"ranked": ["burst-id"]})

            custom_input = tmp_path / "custom-in.json"
            custom_output = tmp_path / "custom-out.json"
            custom_input.write_bytes((tmp_path / "input.json").read_bytes())
            subprocess.run([sys.executable, str(script), str(custom_input), str(custom_output)], cwd=tmp_path, check=True)
            self.assertEqual(custom_output.read_bytes(), default_output)


if __name__ == "__main__":
    unittest.main()
