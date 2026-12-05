"""Rebuild a StudyOptimizer from the sessions the UI has stored, and answer the UI bridge.

The UI keeps every session in its own database, so nothing needs to be saved separately:
each call replays the stored sessions into fresh bandits and a fresh calibrator.
"""
import random
from datetime import datetime

from ai_core.optimizer import StudyOptimizer
from common.constants import (METHODS, SESSION_LENGTHS, SLOT_HOURS, TIME_SLOTS,
                              nearest_length, slot_of_hour)


def _hour(session):
    try:
        return datetime.fromisoformat(session["started_at"]).hour
    except (KeyError, TypeError, ValueError):
        return 12


def build_optimizer(sessions, goals=None):
    """A StudyOptimizer that has learned from `sessions` (and, if given, from `goals`).

    sessions: dicts with started_at, minutes, method, score (0-100), goal_id.
    goals:    dicts with id, task_type, est_hours, units_total, units_done.
    """
    optimizer = StudyOptimizer(METHODS, time_slots=TIME_SLOTS, session_lengths=SESSION_LENGTHS)
    for s in sessions:
        reward = min(1.0, max(0.0, float(s["score"]) / 100.0))
        if s.get("method") in optimizer.bandit.counts:
            optimizer.bandit.update(s["method"], reward)
        optimizer.slot_bandit.update(slot_of_hour(_hour(s)), reward)
        optimizer.length_bandit.update(nearest_length(float(s["minutes"])), reward)

    for g in goals or []:
        if g["units_done"] <= 0 or g["units_total"] <= 0:
            continue
        estimated = g["est_hours"] * 60 * g["units_done"] / g["units_total"]
        actual = sum(float(s["minutes"]) for s in sessions if s.get("goal_id") == g["id"])
        if estimated > 0 and actual > 0:
            optimizer.record_task_time(estimated, actual, g["task_type"])
    return optimizer


def recommend_slot(sessions):
    """What the Study Arena should suggest next: {hour, length, method, reason}."""
    optimizer = build_optimizer(sessions)
    # Thompson sampling is random. Seed it with the number of sessions so the advice stays
    # the same while the page re-runs, and changes only after a new session is logged.
    state = random.getstate()
    random.seed(len(sessions))
    try:
        rec = optimizer.recommend_session()
    finally:
        random.setstate(state)
    return {"hour": SLOT_HOURS[rec["time_slot"]], "length": rec["length"],
            "method": rec["method"], "reason": rec["reason"]}


def calibrate_estimate(task_type, estimate_minutes, goals, sessions):
    """The student's own estimate (minutes) corrected by what we learned about their task type."""
    return build_optimizer(sessions, goals).calibrated_estimate(estimate_minutes, task_type)
