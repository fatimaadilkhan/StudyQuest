"""Time-calibration evaluation: prediction error before and after calibration.

In the simulator the true duration of every task is known: a student with a task-type time
factor f needs  estimate x f  minutes (simulator/profiles.py, `time_factor`). Each simulated
student works through a stream of tasks. For every task we first predict its duration, then
reveal the (noisy) actual duration to the calibrator, exactly as the app would:

  before calibration   predict the student's own estimate, unchanged
  after calibration    predict ai_core.calibration.TimeCalibrator.calibrate(estimate, task_type),
                       using only the tasks finished earlier

Error is the absolute percentage error against the true duration. Early tasks have little
data behind them, so the error is also reported by task number.

Assumptions made here (not taken from the proposal):
  - estimates are 60, 90 or 120 minutes, drawn at random, as in simulator/simulate.py
  - the recorded actual duration is  true x exp(Normal(0, sigma))  with sigma = the student's
    `overrun_sd` unless a fixed sigma is passed

Run from the project root:   python planner/calibration_eval.py
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))

from ai_core.calibration import TimeCalibrator
from common.constants import TASK_TYPES
from simulator.profiles import generate_profiles

TASKS_PER_STUDENT = 16          # 2 new tasks a week for 8 weeks, as in simulator/simulate.py
ESTIMATES = [60, 90, 120]


def run_student(profile, seed, n_tasks=TASKS_PER_STUDENT, sigma=None):
    """Returns two lists of absolute percentage errors, one value per task, in task order:
    (before calibration, after calibration)."""
    rng = np.random.default_rng(seed)
    noise = profile.overrun_sd if sigma is None else sigma
    calibrator = TimeCalibrator()
    before, after = [], []
    for _ in range(n_tasks):
        task_type = str(rng.choice(TASK_TYPES))
        estimate = float(rng.choice(ESTIMATES))
        true = estimate * profile.time_factor[task_type]
        predicted = calibrator.calibrate(estimate, task_type)
        before.append(abs(estimate - true) / true)
        after.append(abs(predicted - true) / true)
        actual = true * math.exp(rng.normal(0.0, noise))
        calibrator.record(estimate, actual, task_type)
    return before, after


def run(students=20, seed=42, n_tasks=TASKS_PER_STUDENT, sigma=None):
    """Arrays of shape (students, n_tasks): {'before': ..., 'after': ...}."""
    before, after = [], []
    for i, profile in enumerate(generate_profiles(students, seed)):
        b, a = run_student(profile, seed * 1000 + i, n_tasks, sigma)
        before.append(b)
        after.append(a)
    return {"before": np.array(before), "after": np.array(after)}


def bootstrap_ci(values, n=5000, seed=0):
    rng = np.random.default_rng(seed)
    means = [rng.choice(values, size=len(values), replace=True).mean() for _ in range(n)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def summarise(result, buckets=4):
    """Plain numbers for printing and charting. Errors are percentages."""
    before, after = 100 * result["before"], 100 * result["after"]
    n_students, n_tasks = before.shape
    per_student_gain = before.mean(axis=1) - after.mean(axis=1)       # positive = calibration helped
    lo, hi = bootstrap_ci(per_student_gain)
    size = n_tasks // buckets
    groups = [(k * size, (k + 1) * size if k < buckets - 1 else n_tasks) for k in range(buckets)]
    return {
        "students": n_students, "tasks": n_tasks,
        "before": float(before.mean()), "after": float(after.mean()),
        "gain": float(per_student_gain.mean()), "gain_ci": (lo, hi),
        "students_improved": int(np.sum(per_student_gain > 0)),
        "by_task_before": before.mean(axis=0), "by_task_after": after.mean(axis=0),
        "groups": [(f"tasks {a + 1}-{b}", float(before[:, a:b].mean()), float(after[:, a:b].mean()))
                   for a, b in groups],
    }


def format_summary(s):
    lines = [f"Time calibration: {s['students']} simulated students, {s['tasks']} tasks each",
             "Mean absolute percentage error against the true task duration (lower is better)", "",
             f"{'':16} {'before':>8} {'after':>8}"]
    lines += [f"{name:16} {b:7.1f}% {a:7.1f}%" for name, b, a in s["groups"]]
    lines.append(f"{'all tasks':16} {s['before']:7.1f}% {s['after']:7.1f}%")
    lo, hi = s["gain_ci"]
    lines += ["", f"Error removed by calibration: {s['gain']:.1f} percentage points per student "
                  f"(95% CI {lo:.1f} to {hi:.1f}). Calibration helped {s['students_improved']} "
                  f"of {s['students']} students."]
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--students", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--tasks", type=int, default=TASKS_PER_STUDENT)
    ap.add_argument("--sigma", type=float, default=None,
                    help="fixed noise on actual durations (default: each student's overrun_sd)")
    args = ap.parse_args()
    print(format_summary(summarise(run(args.students, args.seed, args.tasks, args.sigma))))
