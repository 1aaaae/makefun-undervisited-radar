import unittest

from main import rank_games


def game(gid, visits, daily, favorites=None, session=8.0, age=30):
    if favorites is None:
        favorites = int(visits * 0.06)
    return {
        "id": gid,
        "name": gid,
        "creator": "c",
        "visits": visits,
        "favorites": favorites,
        "avg_session_min": session,
        "days_since_release": age,
        "daily_visits": daily,
    }


def snap(games):
    return {"snapshot_date": "2026-12-04", "games": games}


class RankTests(unittest.TestCase):
    def test_sustained_growth_picked(self):
        daily = [200, 220, 260, 300, 360, 430, 520, 640, 780, 950, 1150, 1400, 1700, 2050]
        out = rank_games(snap([game("g1", 12000, daily)]))
        self.assertEqual(out, ["g1"])

    def test_flat_not_picked(self):
        out = rank_games(snap([game("g2", 20000, [300] * 14)]))
        self.assertEqual(out, [])

    def test_one_day_spike_rejected(self):
        daily = [200] * 13 + [5000]
        out = rank_games(snap([game("g3", 8000, daily)]))
        self.assertEqual(out, [])

    def test_ineligible_excluded(self):
        daily = [200, 220, 260, 300, 360, 430, 520, 640, 780, 950, 1150, 1400, 1700, 2050]
        out = rank_games(snap([game("g4", 30000, daily)]))
        self.assertEqual(out, [])

    def test_deterministic_and_capped(self):
        games = []
        for i in range(15):
            daily = [200 + i * 5 + j * (30 + i) for j in range(14)]
            games.append(game("g%d" % (100 + i), 15000, daily))
        a = rank_games(snap(games))
        b = rank_games(snap(games))
        self.assertEqual(a, b)
        self.assertLessEqual(len(a), 10)


if __name__ == "__main__":
    unittest.main()
