"""Tests for ai_core/insights.py (the Coach Insights text) and its link to the UI bridge."""
import copy

import pytest

import ai_core
from ai_core.insights import MIN_SESSIONS, get_insights, prob_better
from ai_core.history import build_optimizer
from common.constants import SLOT_HOURS
from ui import ai_bridge


def session(slot, score, minutes=60, method="Reading", goal_id=1, day=1):
    hour = SLOT_HOURS[slot]
    return {"started_at": f"2026-12-{day:02d}T{hour:02d}:15:00", "minutes": minutes,
            "score": score, "method": method, "goal_id": goal_id}


GOAL = {"id": 1, "task_type": "Reading", "est_hours": 2.0, "units_total": 4, "units_done": 2}
# This goal's finished half was estimated at 60 minutes.


def evening_beats_morning():
    return ([session("morning", 30, day=d) for d in range(1, 5)]
            + [session("evening", 85, day=d) for d in range(5, 9)])


def text(lines):
    return " ".join(lines)


def test_too_few_sessions_gives_one_encouraging_line():
    for n in range(MIN_SESSIONS):
        lines = get_insights([session("morning", 70)] * n, [GOAL])
        assert len(lines) == 1 and "3 sessions" in lines[0]


def test_always_returns_a_nonempty_list_of_nonempty_strings():
    for sessions in (evening_beats_morning(), [session("night", 50)] * 3,
                     [session("morning", 0)] * 5, [session("evening", 100)] * 5):
        lines = get_insights(sessions, [GOAL])
        assert isinstance(lines, list) and lines
        assert all(isinstance(line, str) and line.strip() for line in lines)


def test_names_the_best_time_of_day():
    lines = get_insights(evening_beats_morning(), [GOAL])
    time_line = next(line for line in lines if "time of day" in line and "best" in line)
    assert "evening is your best time of day" in time_line
    assert "likely to beat morning" in time_line


def test_names_the_best_session_length():
    sessions = ([session("morning", 30, minutes=30, day=d) for d in range(1, 5)]
                + [session("morning", 85, minutes=90, day=d) for d in range(5, 9)])
    lines = get_insights(sessions, [GOAL])
    assert any("90 min is your best session length" in line for line in lines)


def test_names_the_best_method():
    sessions = ([session("morning", 30, method="Notes", day=d) for d in range(1, 5)]
                + [session("morning", 85, method="Practice", day=d) for d in range(5, 9)])
    lines = get_insights(sessions, [GOAL])
    assert any("Practice is your best study method" in line for line in lines)


def test_more_evidence_gives_more_confidence():
    def p_for(n):
        sessions = ([session("morning", 30, day=1)] * n + [session("evening", 85, day=2)] * n)
        optimizer = build_optimizer(sessions)
        return prob_better(optimizer.slot_bandit, "evening", "morning")
    assert p_for(1) < p_for(3) < p_for(10)
    assert 0.5 < p_for(1) < 1


def test_prob_better_is_symmetric_and_half_when_equal():
    optimizer = build_optimizer([session("morning", 60)] * 3 + [session("evening", 60)] * 3)
    bandit = optimizer.slot_bandit
    assert prob_better(bandit, "morning", "evening") == pytest.approx(0.5)
    optimizer = build_optimizer([session("morning", 20)] * 3 + [session("evening", 90)] * 3)
    bandit = optimizer.slot_bandit
    assert prob_better(bandit, "evening", "morning") + prob_better(bandit, "morning", "evening") == pytest.approx(1)


class FixedPosterior:
    """A stand-in bandit with chosen (mean, std) beliefs, to test prob_better on its own."""
    def __init__(self, beliefs):
        self.beliefs = beliefs

    def posterior(self, arm):
        return self.beliefs[arm]


def test_prob_better_matches_the_normal_formula():
    # Difference of means 0.2, combined std sqrt(0.1^2 + 0.1^2): z = 1.414, P = 0.9214
    bandit = FixedPosterior({"a": (0.7, 0.1), "b": (0.5, 0.1)})
    assert prob_better(bandit, "a", "b") == pytest.approx(0.9214, abs=1e-3)


def test_prob_better_is_less_sure_when_beliefs_are_more_uncertain():
    sure = FixedPosterior({"a": (0.7, 0.05), "b": (0.5, 0.05)})
    unsure = FixedPosterior({"a": (0.7, 0.3), "b": (0.5, 0.3)})
    assert prob_better(unsure, "a", "b") < prob_better(sure, "a", "b")
    assert 0.5 < prob_better(unsure, "a", "b") < 0.7


def test_one_option_tried_says_it_cannot_compare_yet():
    lines = get_insights([session("morning", 60)] * 4, [GOAL])
    assert any("only seen one time of day" in line and "cannot compare" in line for line in lines)


def test_mentions_options_not_tried_yet():
    lines = get_insights(evening_beats_morning(), [GOAL])
    assert any("not seen you try these times of day" in line and "afternoon" in line and "night" in line
               for line in lines)


def test_singular_session_wording():
    sessions = [session("morning", 30)] * 3 + [session("evening", 85)]
    lines = get_insights(sessions, [GOAL])
    assert not any("1 sessions" in line for line in lines)
    assert any("over 1 session (" in line for line in lines)


def test_calibration_line_says_longer_when_tasks_overrun():
    # The goal's finished half was estimated at 60 min; the sessions on it total 120 min.
    sessions = [session("morning", 60, minutes=40, day=d) for d in range(1, 4)]
    lines = get_insights(sessions, [GOAL])
    line = next(line for line in lines if line.startswith("For reading"))
    assert "more time than you plan" in line
    assert "from 1 task" in line
    assert float(line.split("by x")[1].rstrip(".")) > 1.0


def test_calibration_line_says_less_when_tasks_finish_early():
    sessions = [session("morning", 60, minutes=10, day=d) for d in range(1, 4)]   # 30 min vs 60 estimated
    lines = get_insights(sessions, [GOAL])
    assert any(line.startswith("For reading") and "less time than you plan" in line for line in lines)


def test_no_calibration_line_when_estimates_are_accurate_or_unknown():
    accurate = [session("morning", 60, minutes=20, day=d) for d in range(1, 4)]       # exactly 60 min
    assert not any(line.startswith("For ") for line in get_insights(accurate, [GOAL]))
    unfinished = dict(GOAL, units_done=0)
    assert not any(line.startswith("For ") for line in get_insights(evening_beats_morning(), [unfinished]))


def test_calibration_is_shrunk_towards_the_students_plan():
    """One overrun task must not be taken at face value: 4.5x observed, a smaller correction used."""
    sessions = [session("morning", 60, minutes=90, day=d) for d in range(1, 4)]   # 270 min vs 60 estimated
    line = next(l for l in get_insights(sessions, [GOAL]) if l.startswith("For reading"))
    multiplier = float(line.split("by x")[1].rstrip("."))
    assert 1.0 < multiplier < 4.5


def test_is_deterministic_and_does_not_change_its_inputs():
    sessions, goals = evening_beats_morning(), [GOAL]
    before = copy.deepcopy((sessions, goals))
    assert get_insights(sessions, goals) == get_insights(sessions, goals)
    assert (sessions, goals) == before


def test_survives_a_bad_timestamp():
    sessions = evening_beats_morning()
    sessions[0] = dict(sessions[0], started_at="not a date")
    assert get_insights(sessions, [GOAL])


# ---- the UI bridge uses the real function -----------------------------------------------------

def test_ai_core_exports_get_insights():
    assert ai_core.get_insights is get_insights
    assert "get_insights" in ai_core.__all__


def test_bridge_finds_the_real_function_and_returns_its_text():
    assert ai_bridge._find("ai_core", "get_insights") is get_insights
    sessions = evening_beats_morning()
    assert ai_bridge.get_insights(sessions, [GOAL]) == get_insights(sessions, [GOAL])
    assert "evening is your best time of day" in text(ai_bridge.get_insights(sessions, [GOAL]))
