"""Tests for planner/core.py and planner/api.py (the constraint-based planner and annealing).

The promises checked here:
  - a plan never overlaps blocks and never goes over MAX_DAILY_MIN in a day
  - blocks stay inside the free hours
  - the same inputs and seed give the same plan
  - build_weekly_plan (what the UI calls) respects the free hours it was given

The checks on plans are written independently of Problem.feasible, so a bug in
feasible() cannot hide itself.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta

import pytest

from common.constants import SLOT_WINDOWS
from planner.api import build_weekly_plan
from planner.core import (CELL_MIN, MAX_DAILY_MIN, Block, Problem, Task, build_cells,
                          plan_to_records, records_to_plan, replan, solve)

FOUR_HOURS = 240                                      # the proposal's daily study limit, in minutes
NOW = datetime(2026, 3, 2, 7, 0)                      # a Monday morning
WEEKDAY_WINDOWS = [("08:00", "12:00"), ("18:00", "21:00")]
WINDOWS = {d: WEEKDAY_WINDOWS for d in range(7)}
METHODS = ["greedy", "hill", "sa"]


def quality(slot, length):
    return 0.8


def busy_tasks():
    """More work than fits comfortably, so the planner is pushed against its limits."""
    return [Task(i + 1, "Reading", NOW + timedelta(days=2 + i, hours=16), 240.0) for i in range(4)]


def make_problem(windows=WINDOWS, tasks=None, now=NOW):
    return Problem(tasks or busy_tasks(), windows, now, quality)


def hhmm(text):
    h, m = map(int, text.split(":"))
    return h * 60 + m


def assert_no_overlap(records):
    ordered = sorted(records, key=lambda r: r["start"])
    for a, b in zip(ordered, ordered[1:]):
        assert a["start"] + timedelta(minutes=a["length"]) <= b["start"], f"overlap: {a} and {b}"


def assert_daily_limit(records, limit=FOUR_HOURS):
    per_day = defaultdict(int)
    for r in records:
        per_day[r["start"].date()] += r["length"]
    for day, minutes in per_day.items():
        assert minutes <= limit, f"{day} has {minutes} minutes planned (limit {limit})"


def assert_inside_windows(records, windows):
    for r in records:
        start = r["start"].hour * 60 + r["start"].minute
        end = start + r["length"]
        day_windows = windows.get(r["start"].weekday(), [])
        assert any(hhmm(a) <= start and end <= hhmm(b) for a, b in day_windows), \
            f"block {r['start']} for {r['length']} min is outside the free hours"


def test_daily_limit_constant_is_four_hours():
    assert MAX_DAILY_MIN == FOUR_HOURS


# ---- hard constraints on solved plans ----------------------------------------------------

@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_plan_never_overlaps_and_respects_daily_limit(method, seed):
    problem = make_problem()
    records = plan_to_records(problem, solve(problem, method, iterations=1500, seed=seed))
    assert records, "the planner should place some blocks for this workload"
    assert_no_overlap(records)
    assert_daily_limit(records)


@pytest.mark.parametrize("method", METHODS)
def test_daily_limit_holds_with_very_long_free_windows(method):
    # 14 free hours a day and plenty of work: only the hard rule can stop the planner at 4 h.
    windows = {d: [("08:00", "22:00")] for d in range(7)}
    tasks = [Task(i + 1, "Coding", NOW + timedelta(days=3, hours=16), 600.0) for i in range(3)]
    problem = make_problem(windows, tasks)
    records = plan_to_records(problem, solve(problem, method, iterations=1500, seed=3))
    assert records
    assert_no_overlap(records)
    assert_daily_limit(records)


@pytest.mark.parametrize("method", METHODS)
def test_blocks_stay_inside_free_hours_and_after_now(method):
    problem = make_problem()
    records = plan_to_records(problem, solve(problem, method, iterations=1500, seed=4))
    assert_inside_windows(records, WINDOWS)
    assert all(r["start"] >= NOW for r in records)
    assert all(r["length"] in (30, 60, 90) for r in records)


def test_no_blocks_on_days_with_no_free_hours():
    windows = {d: WEEKDAY_WINDOWS for d in range(7) if d != 2}        # no free time on Wednesday
    problem = make_problem(windows)
    records = plan_to_records(problem, solve(problem, "sa", iterations=1500, seed=5))
    assert all(r["start"].weekday() != 2 for r in records)


# ---- Problem.feasible rejects each kind of violation ---------------------------------------

def test_feasible_accepts_a_valid_plan_and_rejects_each_violation():
    problem = make_problem()
    # Monday morning is cells 0..7 (08:00-12:00), Monday evening is cells 8..13 (18:00-21:00).
    assert problem.cells[0].start == datetime(2026, 3, 2, 8, 0)
    assert problem.cells[8].start == datetime(2026, 3, 2, 18, 0)

    full_morning = [Block(1, 0, 3), Block(1, 3, 3), Block(1, 6, 2)]      # exactly 240 minutes
    assert problem.feasible(full_morning)

    assert not problem.feasible([Block(1, 0, 2), Block(1, 1, 1)])         # overlap
    assert not problem.feasible(full_morning + [Block(1, 8, 1)])          # 270 min in one day
    assert not problem.feasible([Block(1, 7, 2)])                         # crosses two free windows
    assert not problem.feasible([Block(99, 0, 1)])                        # unknown task
    assert not problem.feasible([Block(1, 0, 4)])                         # not 30/60/90 minutes
    assert not problem.feasible([Block(1, len(problem.cells) - 1, 2)])    # runs off the end


def test_build_cells_only_returns_future_half_hours():
    cells = build_cells({0: [("08:00", "10:00")]}, datetime(2026, 3, 2, 9, 0), days=1)
    assert [c.start.strftime("%H:%M") for c in cells] == ["09:00", "09:30"]
    assert all(c.start >= datetime(2026, 3, 2, 9, 0) for c in cells)


# ---- determinism -----------------------------------------------------------------------------

@pytest.mark.parametrize("method", METHODS)
def test_same_seed_gives_same_plan(method):
    first = make_problem(), make_problem()
    plans = [plan_to_records(p, solve(p, method, iterations=1500, seed=11)) for p in first]
    assert plans[0] == plans[1]


def test_annealing_is_never_worse_than_its_greedy_start():
    problem = make_problem()
    greedy_cost = problem.cost(solve(problem, "greedy"))
    sa_cost = problem.cost(solve(problem, "sa", iterations=1500, seed=0))
    assert sa_cost <= greedy_cost + 1e-9


# ---- replanning ------------------------------------------------------------------------------

def test_replan_after_missed_days_is_feasible_and_starts_later():
    problem = make_problem()
    old = plan_to_records(problem, solve(problem, "sa", iterations=1500, seed=1))
    later = NOW + timedelta(days=2)                                        # two days were missed
    new_problem = make_problem(now=later)
    records = plan_to_records(new_problem, replan(new_problem, old, "sa", iterations=1500, seed=2))
    assert records
    assert all(r["start"] >= later for r in records)
    assert_no_overlap(records)
    assert_daily_limit(records)
    assert_inside_windows(records, WINDOWS)


def test_records_to_plan_drops_records_that_no_longer_fit():
    problem = make_problem(now=NOW + timedelta(days=2))
    stale = [{"task_id": 1, "start": NOW + timedelta(hours=1), "length": 60, "slot": "morning"}]
    assert records_to_plan(problem, stale) == []


# ---- build_weekly_plan: what the UI calls ---------------------------------------------------

START_DAY = date(2026, 3, 2)                          # a Monday
API_NOW = datetime(2026, 3, 2, 0, 0)


def ui_goal(goal_id, deadline_days=5, est_hours=3.0, **overrides):
    goal = {"id": goal_id, "title": f"Goal {goal_id}", "task_type": "Reading",
            "units_total": 10, "units_done": 0, "est_hours": est_hours,
            "deadline": (START_DAY + timedelta(days=deadline_days)).isoformat(), "completed": 0}
    goal.update(overrides)
    return goal


def weekly_plan(goals, availability, sessions=()):
    return build_weekly_plan(goals, availability, list(sessions), START_DAY, now=API_NOW)


def slot_windows():
    return list(SLOT_WINDOWS.values())


def test_weekly_plan_blocks_are_inside_the_free_hours():
    availability = [2.0, 3.0, 1.5, 2.5, 2.0, 4.0, 1.0]                   # hours free, Monday first
    blocks = weekly_plan([ui_goal(1), ui_goal(2, deadline_days=6, est_hours=4.0)], availability)
    assert blocks

    per_day = defaultdict(int)
    for b in blocks:
        start, end = b["start_min"], b["start_min"] + b["minutes"]
        assert any(hhmm(a) <= start and end <= hhmm(z) for a, z in slot_windows()), \
            f"block at minute {start} for {b['minutes']} is outside every free slot"
        per_day[date.fromisoformat(b["day"])] += b["minutes"]
    for day, minutes in per_day.items():
        assert minutes <= availability[day.weekday()] * 60, \
            f"{day} has {minutes} min planned but only {availability[day.weekday()]} h are free"


def test_weekly_plan_never_exceeds_four_hours_a_day():
    blocks = weekly_plan([ui_goal(1, est_hours=20.0), ui_goal(2, est_hours=20.0)], [8.0] * 7)
    per_day = defaultdict(int)
    for b in blocks:
        per_day[b["day"]] += b["minutes"]
    assert per_day, "expected some blocks"
    assert max(per_day.values()) <= FOUR_HOURS


def test_weekly_plan_blocks_do_not_overlap():
    blocks = weekly_plan([ui_goal(1), ui_goal(2, est_hours=5.0)], [3.0] * 7)
    spans = sorted((b["day"], b["start_min"], b["start_min"] + b["minutes"]) for b in blocks)
    for (d1, _, end1), (d2, start2, _) in zip(spans, spans[1:]):
        if d1 == d2:
            assert end1 <= start2


def test_weekly_plan_is_deterministic():
    goals = [ui_goal(1), ui_goal(2, deadline_days=6, est_hours=4.0)]
    assert weekly_plan(goals, [2.0] * 7) == weekly_plan(goals, [2.0] * 7)


def test_weekly_plan_block_shape_matches_what_the_ui_expects():
    blocks = weekly_plan([ui_goal(1)], [2.0] * 7)
    assert blocks
    for b in blocks:
        assert set(b) == {"day", "start_min", "minutes", "goal_id", "reason"}
        assert b["goal_id"] == 1
        assert b["minutes"] in (30, 60, 90)
        assert isinstance(b["reason"], str) and b["reason"]


def test_weekly_plan_skips_completed_goals_and_empty_input():
    assert weekly_plan([], [2.0] * 7) == []
    assert weekly_plan([ui_goal(1, completed=1)], [2.0] * 7) == []
    assert weekly_plan([ui_goal(1, units_done=10)], [2.0] * 7) == []     # no work left
    assert weekly_plan([ui_goal(1)], [0.0] * 7) == []                    # no free hours at all


def test_weekly_plan_does_not_place_blocks_after_the_deadline():
    blocks = weekly_plan([ui_goal(1, deadline_days=2, est_hours=2.0)], [3.0] * 7)
    assert blocks
    assert all(b["day"] <= (START_DAY + timedelta(days=2)).isoformat() for b in blocks)
