"""build_weekly_plan: the one function the UI calls to get a weekly timetable.

The UI hands over its own plain dicts (goals, free hours per weekday, past sessions).
This file turns them into a planner Problem, solves it, and returns UI blocks.
"""
import logging
from datetime import date, datetime, time, timedelta

from common.constants import SESSION_LENGTHS, SLOT_WINDOWS, TIME_SLOTS
from planner.core import Problem, Task, plan_to_records, solve

log = logging.getLogger("studyquest.planner")

HORIZON_DAYS = 7
ITERATIONS = 3000


def _learned(goals, sessions):
    """(quality, time_ratio, slot_score) learned from the student's history.

    quality(slot, length): 0-1, the student's best slot and length count as 1.0.
    time_ratio(task_type): how much longer (or shorter) tasks really take than the estimate.
    slot_score: expected fruitfulness per slot, used to order free time and explain blocks.
    Falls back to neutral values if the AI core is not available.
    """
    try:
        from ai_core import build_optimizer
        opt = build_optimizer(sessions, goals)
        slot_score = {s: opt.slot_bandit.posterior(s)[0] for s in TIME_SLOTS}
        length_score = {n: opt.length_bandit.posterior(n)[0] for n in SESSION_LENGTHS}
        best_slot, best_length = max(slot_score.values()), max(length_score.values())

        def quality(slot, length):
            return max(0.05, slot_score[slot] / best_slot) * max(0.05, length_score[length] / best_length)

        def time_ratio(task_type):
            return min(3.0, max(0.5, opt.calibrator.multiplier(task_type)))

        return quality, time_ratio, slot_score
    except Exception:
        log.exception("could not read what the AI core learned; planning with neutral values")
        return (lambda slot, length: 1.0), (lambda task_type: 1.0), {s: 0.5 for s in TIME_SLOTS}


def _windows(availability, slot_score):
    """Hours free per weekday (Mon..Sun) -> time windows, using the best slots first."""
    order = sorted(TIME_SLOTS, key=lambda s: -slot_score[s])       # stable: ties keep slot order
    windows = {}
    for weekday in range(7):
        left = int(round(float(availability[weekday]) * 2)) * 30   # minutes, whole half hours
        day = []
        for slot in order:
            if left < 30:
                break
            start, end = SLOT_WINDOWS[slot]
            sh, sm = map(int, start.split(":"))
            eh, em = map(int, end.split(":"))
            use = min(left, (eh * 60 + em) - (sh * 60 + sm)) // 30 * 30
            stop = sh * 60 + sm + use
            day.append((start, f"{stop // 60:02d}:{stop % 60:02d}"))
            left -= use
        windows[weekday] = day
    return windows


def _planning_start(start_day):
    if start_day > date.today():
        return datetime.combine(start_day, time.min)
    now = datetime.now().replace(second=0, microsecond=0)
    if now.minute > 30:
        return now.replace(minute=0) + timedelta(hours=1)
    if now.minute > 0:
        return now.replace(minute=30)
    return now


def _reason(goal, remaining_min, block_day, overdue, slot, slot_score, has_history):
    left = (date.fromisoformat(goal["deadline"]) - block_day).days
    if overdue:
        when = "overdue"
    else:
        when = "due today" if left == 0 else f"due in {left} days"
    text = f"{goal['title']} is {when} with about {remaining_min / 60:.1f}h left."
    if has_history:
        rank = sorted(TIME_SLOTS, key=lambda s: -slot_score[s]).index(slot) + 1
        text += (f" {slot.capitalize()} is your best time of day." if rank == 1
                 else f" {slot.capitalize()} is your #{rank} time of day.")
    return text


def build_weekly_plan(goals, availability, sessions, start_day, now=None):
    """goals: UI goal dicts. availability: 7 numbers (hours free, Monday first).
    sessions: UI session dicts. start_day: a date. now: only for simulations that
    run in a pretend calendar (the app leaves it out).
    Returns [{day (ISO date), start_min, minutes, goal_id, reason}, ...]."""
    now = now or _planning_start(start_day)
    quality, time_ratio, slot_score = _learned(goals, sessions)

    tasks, by_id, overdue = [], {}, set()
    for g in goals:
        if g["completed"]:
            continue
        remaining = g["est_hours"] * 60 * (1 - g["units_done"] / max(1, g["units_total"]))
        if remaining <= 0:
            continue
        deadline = datetime.combine(date.fromisoformat(g["deadline"]), time(23, 59))
        if deadline <= now:                       # already overdue: plan it as soon as possible
            overdue.add(g["id"])
            deadline = datetime.combine(now.date() + timedelta(days=1), time(23, 59))
        tasks.append(Task(g["id"], g["task_type"], deadline, remaining))
        by_id[g["id"]] = (g, remaining)
    if not tasks:
        return []

    problem = Problem(tasks, _windows(availability, slot_score), now, quality, time_ratio,
                      days=HORIZON_DAYS)
    if not problem.cells:
        return []
    plan = solve(problem, "sa", iterations=ITERATIONS, seed=0)

    blocks = []
    for r in plan_to_records(problem, plan):
        goal, remaining = by_id[r["task_id"]]
        blocks.append({
            "day": r["start"].date().isoformat(),
            "start_min": r["start"].hour * 60 + r["start"].minute,
            "minutes": r["length"],
            "goal_id": r["task_id"],
            "reason": _reason(goal, remaining, r["start"].date(), r["task_id"] in overdue,
                              r["slot"], slot_score, bool(sessions)),
        })
    return blocks
