import random
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

import ai_core
from ai_core import interface

METHODS = ["Pomodoro", "Active recall"]
MONDAY = date(2026, 12, 7)


def session(days_back, hour, score, minutes=45, method="Pomodoro", goal_id=1):
    started = (datetime(2026, 12, 7) - timedelta(days=days_back)).replace(hour=hour)
    return {"started_at": started.isoformat(timespec="seconds"), "minutes": minutes,
            "units_done": 1, "focus": 4, "distractions": 1, "energy": 4,
            "method": method, "goal_id": goal_id, "score": score}


def goal(gid, title, est_hours, deadline, done=0, total=4, task_type="Reading", completed=0):
    return {"id": gid, "title": title, "est_hours": est_hours, "units_done": done,
            "units_total": total, "deadline": deadline.isoformat(), "completed": completed,
            "task_type": task_type}


def evening_history():
    """Evening sessions go well; every other time of day goes badly."""
    rows = []
    for i in range(1, 13):
        rows.append(session(i, 19, 90, goal_id=0))
        rows.append(session(i + 20, 8, 30, goal_id=0))
        rows.append(session(i + 40, 15, 30, goal_id=0))
    return rows


class TestPackageNames(unittest.TestCase):
    def test_the_five_names_the_app_looks_up_exist(self):
        for name in ("fruitfulness_score", "recommend_slot", "calibrate_estimate",
                     "build_weekly_plan", "get_insights"):
            self.assertTrue(callable(getattr(ai_core, name)), name)

    def test_buckets_match_the_app(self):
        try:
            from ui import ai_bridge
        except Exception as exc:  # the app's folder is not importable here
            self.skipTest(f"ui.ai_bridge not importable: {exc}")
        self.assertEqual(interface.HOUR_BUCKETS, ai_bridge.HOUR_BUCKETS)
        self.assertEqual(interface.HOUR_REP, ai_bridge.HOUR_REP)
        self.assertEqual(interface.LENGTH_BUCKETS, ai_bridge.LENGTH_BUCKETS)
        self.assertEqual(interface.LENGTH_REP, ai_bridge.LENGTH_REP)
        for hour in range(24):
            self.assertEqual(interface.bucket_hour(hour), ai_bridge.bucket_hour(hour))
        for minutes in (0, 10, 24, 25, 39, 40, 60, 61, 120):
            self.assertEqual(interface.bucket_length(minutes), ai_bridge.bucket_length(minutes))


class TestFruitfulnessAdapter(unittest.TestCase):
    def test_known_values_on_the_zero_to_100_scale(self):
        self.assertAlmostEqual(ai_core.fruitfulness_score(80, 2, 5, 0, 5), 100.0)
        self.assertAlmostEqual(ai_core.fruitfulness_score(40, 0, 1, 5, 1), 0.0)
        self.assertAlmostEqual(ai_core.fruitfulness_score(40, 1, 4, 1, 4), 86.0)

    def test_short_sessions_still_count_as_one_unit(self):
        self.assertAlmostEqual(ai_core.fruitfulness_score(10, 1, 5, 0, 5), 100.0)

    def test_bad_input_raises_so_the_app_can_fall_back(self):
        with self.assertRaises(ValueError):
            ai_core.fruitfulness_score(40, 1, 6, 0, 3)
        with self.assertRaises(ValueError):
            ai_core.fruitfulness_score(40, None, 3, 0, 3)


@mock.patch.object(interface, "_methods", return_value=METHODS)
class TestRecommendSlot(unittest.TestCase):
    def test_cold_start_uses_gentle_defaults(self, _):
        rec = ai_core.recommend_slot([])
        self.assertEqual((rec["hour"], rec["length"], rec["method"]), (10, 25, "Pomodoro"))
        self.assertIn("Not enough sessions", rec["reason"])

    def test_learns_the_best_time_of_day(self, _):
        rec = ai_core.recommend_slot(evening_history())
        self.assertEqual(rec["hour"], interface.HOUR_REP["Evening"])
        self.assertIn("Evening worked well in 12 of 12", rec["reason"])

    def test_same_history_gives_the_same_answer_and_leaves_random_alone(self, _):
        history = evening_history()
        random.seed(5)
        before = random.getstate()
        first = ai_core.recommend_slot(history)
        self.assertEqual(random.getstate(), before)
        self.assertEqual(first, ai_core.recommend_slot(history))

    def test_result_has_what_the_app_needs(self, _):
        rec = ai_core.recommend_slot(evening_history())
        self.assertTrue({"hour", "length", "method", "reason"} <= set(rec))
        self.assertIn(rec["method"], METHODS)
        self.assertIn(rec["hour"], interface.HOUR_REP.values())
        self.assertIn(rec["length"], interface.LENGTH_REP.values())

    def test_says_so_when_it_is_testing_something_other_than_the_best(self, _):
        found = False
        for shift in range(40):  # with little data it often tries a slot it knows less about
            rec = ai_core.recommend_slot([session(1 + shift, 19, 80)])
            if rec["hour"] != interface.HOUR_REP["Evening"]:
                self.assertIn("Evening is your best time so far", rec["reason"])
                self.assertIn("You have not tried", rec["reason"])
                found = True
        self.assertTrue(found)

    def test_scores_sessions_that_have_no_stored_score(self, _):
        history = [dict(s) for s in evening_history()]
        for s in history:
            del s["score"]
        self.assertIsNotNone(ai_core.recommend_slot(history))

    def test_unusable_sessions_are_skipped(self, _):
        history = evening_history() + [{"started_at": "bad", "minutes": 30, "units_done": None,
                                        "focus": None, "energy": None}]
        self.assertEqual(ai_core.recommend_slot(history)["hour"], 19)

    def test_no_methods_known_returns_none_so_the_app_uses_its_own(self, patched):
        patched.return_value = []
        self.assertIsNone(ai_core.recommend_slot([]))

    def test_unknown_method_in_a_session_does_not_crash(self, _):
        history = evening_history() + [session(3, 19, 80, method="Mystery")]
        self.assertIsNotNone(ai_core.recommend_slot(history))


class TestCalibrateEstimate(unittest.TestCase):
    def setUp(self):
        # planned for the finished part: 2h * 2/4 = 60 min; really took 90 min
        self.goals = [goal(1, "Essay", 2, MONDAY, done=2, total=4, task_type="Writing")]
        self.sessions = [session(1, 10, 70, minutes=90, goal_id=1)]

    def test_needs_goals_otherwise_returns_none(self):
        self.assertIsNone(ai_core.calibrate_estimate("Writing", 60, self.sessions))

    def test_slow_task_types_get_longer_estimates(self):
        corrected = ai_core.calibrate_estimate("Writing", 120, self.sessions, self.goals)
        self.assertGreater(corrected, 120)
        self.assertLess(corrected, 180)  # shrunk toward no correction, not the raw 1.5x

    def test_no_history_means_no_correction(self):
        self.assertAlmostEqual(ai_core.calibrate_estimate("Writing", 120, [], []), 120)

    def test_correction_is_limited_to_three_times(self):
        goals = [goal(1, "Essay", 1, MONDAY, done=4, total=4, task_type="Writing")]
        sessions = [session(1, 10, 70, minutes=6000, goal_id=1)]
        self.assertLessEqual(ai_core.calibrate_estimate("Writing", 100, sessions, goals), 300.0 + 1e-6)

    def test_bad_estimate_returns_none(self):
        self.assertIsNone(ai_core.calibrate_estimate("Writing", 0, self.sessions, self.goals))


@mock.patch.object(interface, "_methods", return_value=METHODS)
class TestInsights(unittest.TestCase):
    def test_too_few_sessions(self, _):
        out = ai_core.get_insights([session(1, 19, 80)], [])
        self.assertEqual(len(out), 1)
        self.assertIn("at least 3 sessions", out[0])

    def test_finds_the_best_time_and_reports_its_average(self, _):
        out = ai_core.get_insights(evening_history(), [])
        self.assertTrue(all(isinstance(x, str) for x in out))
        self.assertTrue(any("best time of day is evening (average 90/100)" in x for x in out))

    def test_reports_tasks_that_take_longer_than_planned(self, _):
        goals = [goal(1, "Essay", 2, MONDAY, done=2, total=4, task_type="Writing")]
        history = evening_history() + [session(1, 19, 80, minutes=240, goal_id=1)]
        out = ai_core.get_insights(history, goals)
        self.assertTrue(any(x.startswith("Writing tasks take you about") and "longer" in x for x in out))

    def test_reports_tasks_that_take_less_time(self, _):
        goals = [goal(1, "Essay", 4, MONDAY, done=4, total=4, task_type="Writing")]
        history = evening_history() + [session(1, 19, 80, minutes=60, goal_id=1)]
        out = ai_core.get_insights(history, goals)
        self.assertTrue(any("Writing tasks take you about" in x and "less time" in x for x in out))


@mock.patch.object(interface, "_methods", return_value=METHODS)
class TestBuildWeeklyPlan(unittest.TestCase):
    def setUp(self):
        self.goals = [goal(1, "Lab report", 2, MONDAY + timedelta(days=3), done=0, total=2),
                      goal(2, "AI project", 4, MONDAY + timedelta(days=5), done=1, total=4)]
        self.free = [2.0] * 7

    def plan(self, goals=None, free=None, sessions=None, start=MONDAY):
        return ai_core.build_weekly_plan(self.goals if goals is None else goals,
                                         self.free if free is None else free,
                                         evening_history() if sessions is None else sessions, start)

    def test_blocks_have_the_fields_the_app_expects(self, _):
        plan = self.plan()
        self.assertGreater(len(plan), 0)
        for block in plan:
            self.assertEqual(set(block), {"day", "start_min", "minutes", "goal_id", "reason"})
            self.assertIn(block["goal_id"], (1, 2))
            self.assertTrue(block["reason"])
            self.assertTrue(10 <= block["minutes"] <= 60)
            date.fromisoformat(block["day"])

    def test_stays_inside_the_seven_days_and_the_daily_availability(self, _):
        free = [1.0, 2.0, 1.5, 2.0, 1.0, 3.0, 0.5]
        plan = self.plan(free=free)
        per_day = {}
        for block in plan:
            offset = (date.fromisoformat(block["day"]) - MONDAY).days
            self.assertTrue(0 <= offset < 7)
            per_day[offset] = per_day.get(offset, 0) + block["minutes"]
        for offset, minutes in per_day.items():
            self.assertLessEqual(minutes, free[offset] * 60 + 15)  # a block may round up by under 15

    def test_no_two_blocks_share_a_day_and_start_time(self, _):
        plan = self.plan()
        keys = [(b["day"], b["start_min"]) for b in plan]
        self.assertEqual(len(keys), len(set(keys)))

    def test_work_due_this_week_is_planned_in_full_and_on_time(self, _):
        plan = self.plan(sessions=[])
        lab = [b for b in plan if b["goal_id"] == 1]
        self.assertTrue(all(date.fromisoformat(b["day"]) <= MONDAY + timedelta(days=3) for b in lab))
        self.assertGreaterEqual(sum(b["minutes"] for b in lab), 120)
        self.assertLessEqual(sum(b["minutes"] for b in lab), 120 + 5)

    def test_far_deadlines_get_only_their_share_of_the_week(self, _):
        far = [goal(1, "Thesis", 20, MONDAY + timedelta(days=34), done=0, total=20)]
        planned = sum(b["minutes"] for b in self.plan(goals=far, sessions=[]))
        self.assertGreater(planned, 0)
        self.assertLess(planned, 20 * 60 / 2)

    def test_overdue_work_goes_first(self, _):
        goals = [goal(1, "Old quiz", 1, MONDAY - timedelta(days=2), done=0, total=2)]
        plan = self.plan(goals=goals, sessions=[])
        self.assertEqual(plan[0]["day"], MONDAY.isoformat())
        self.assertIn("overdue", plan[0]["reason"])

    def test_completed_goals_and_empty_weeks_give_an_empty_plan(self, _):
        done = [goal(1, "Done", 1, MONDAY + timedelta(days=2), done=2, total=2, completed=1)]
        self.assertEqual(self.plan(goals=done), [])
        self.assertEqual(self.plan(free=[0.0] * 7), [])
        self.assertEqual(self.plan(goals=[]), [])

    def test_the_same_data_gives_the_same_plan(self, _):
        self.assertEqual(self.plan(), self.plan())

    def test_a_datetime_start_day_is_accepted(self, _):
        self.assertEqual(self.plan(start=datetime(2026, 12, 7, 9, 30)), self.plan())

    def test_duplicate_goal_titles_do_not_break_the_plan(self, _):
        goals = [goal(1, "Read", 1, MONDAY + timedelta(days=2)),
                 goal(2, "Read", 1, MONDAY + timedelta(days=4))]
        plan = self.plan(goals=goals, sessions=[])
        self.assertEqual({b["goal_id"] for b in plan}, {1, 2})

    def test_too_much_work_is_cut_to_fit_the_free_time(self, _):
        huge = [goal(1, "Everything", 100, MONDAY + timedelta(days=2), done=0, total=10)]
        plan = self.plan(goals=huge, free=[1.0] * 7, sessions=[])
        self.assertLessEqual(sum(b["minutes"] for b in plan), 7 * 60 + 20)


if __name__ == "__main__":
    unittest.main()