import unittest
from datetime import datetime, timedelta

from ai_core import build_optimizer, calibrate_estimate, recommend_slot
from common.constants import METHODS, SESSION_LENGTHS, SLOT_HOURS


def session(hour, minutes, score, method="Reading", goal_id=1, days_ago=1):
    started = (datetime(2026, 1, 20, hour) - timedelta(days=days_ago)).isoformat()
    return {"started_at": started, "minutes": minutes, "score": score,
            "method": method, "goal_id": goal_id}


class TestHistory(unittest.TestCase):
    def test_recommendation_without_history_is_valid(self):
        rec = recommend_slot([])
        self.assertIn(rec["hour"], SLOT_HOURS.values())
        self.assertIn(rec["length"], SESSION_LENGTHS)
        self.assertIn(rec["method"], METHODS)
        self.assertTrue(rec["reason"])

    def test_recommendation_is_stable_for_the_same_history(self):
        history = [session(19, 60, 80), session(9, 30, 30)]
        self.assertEqual(recommend_slot(history), recommend_slot(history))

    def test_bandits_learn_from_stored_sessions(self):
        history = [session(19, 60, 90, "Practice", days_ago=d) for d in range(1, 8)]
        history += [session(9, 30, 20, "Reading", days_ago=d) for d in range(1, 8)]
        opt = build_optimizer(history)
        self.assertGreater(opt.slot_bandit.posterior("evening")[0],
                           opt.slot_bandit.posterior("morning")[0])
        self.assertGreater(opt.length_bandit.posterior(60)[0],
                           opt.length_bandit.posterior(30)[0])
        self.assertGreater(opt.bandit.posterior("Practice")[0],
                           opt.bandit.posterior("Reading")[0])

    def test_unknown_method_is_ignored(self):
        opt = build_optimizer([session(9, 30, 50, method="Napping")])
        self.assertEqual(opt.slot_bandit.counts["morning"], 1)

    def test_calibration_learns_that_tasks_take_longer(self):
        goals = [{"id": 1, "task_type": "Reading", "est_hours": 2, "units_total": 4, "units_done": 2}]
        history = [session(9, 120, 70, goal_id=1)]          # 1h estimated, 2h actually spent
        self.assertGreater(calibrate_estimate("Reading", 60, goals, history), 60)

    def test_calibration_without_data_changes_nothing(self):
        self.assertAlmostEqual(calibrate_estimate("Reading", 60, [], []), 60)


if __name__ == "__main__":
    unittest.main()
