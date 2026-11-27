import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))

from database.db import get_connection
from planner.db_io import estimate_quality, load_time_ratio, load_windows
from planner.core import (Problem, Task, plan_to_records, records_to_plan,
                          replan, solve)

NOW = datetime(2026, 3, 2, 7, 0)       # a Monday morning
TASK_TYPES = ["reading", "problem_solving", "writing", "revision"]
METHODS = ["greedy", "hill", "sa"]


def make_tasks(rng, n=6):
    """A busy week: n tasks with deadlines 2-9 days away."""
    return [
        Task(task_id=i + 1,
             task_type=str(rng.choice(TASK_TYPES)),
             deadline=NOW + timedelta(days=int(rng.integers(2, 10)), hours=16),
             remaining_min=float(rng.choice([60, 90, 120, 180])))
        for i in range(n)
    ]


def compare_methods(conn, iterations=4000, seed=42):
    rng = np.random.default_rng(seed)
    student_ids = [r[0] for r in conn.execute("SELECT student_id FROM students ORDER BY 1")]
    totals = {m: {} for m in METHODS}
    for sid in student_ids:
        problem = Problem(make_tasks(rng), load_windows(conn, sid), NOW,
                          estimate_quality(conn, sid), load_time_ratio(conn, sid))
        for m in METHODS:
            s = problem.summary(solve(problem, m, iterations=iterations, seed=sid))
            for k, v in s.items():
                totals[m][k] = totals[m].get(k, 0) + v

    n = len(student_ids)
    print(f"Average over {n} students ({iterations} iterations)\n")
    print(f"{'method':8} {'cost':>8} {'tasks at risk':>14} {'shortfall min':>14} {'overloaded days':>16}")
    for m in METHODS:
        t = totals[m]
        print(f"{m:8} {t['cost'] / n:8.1f} {t['tasks_at_risk'] / n:14.2f} "
              f"{t['shortfall_min'] / n:14.1f} {t['overloaded_days'] / n:16.2f}")


def replan_demo(conn, student_id=1, seed=7):
    """The student skips everything planned for Monday and Tuesday. Replan from Wednesday."""
    rng = np.random.default_rng(seed)
    windows = load_windows(conn, student_id)
    quality, ratio = estimate_quality(conn, student_id), load_time_ratio(conn, student_id)
    tasks = make_tasks(rng)

    p1 = Problem(tasks, windows, NOW, quality, ratio)
    plan1 = solve(p1, "sa", seed=1)
    records = plan_to_records(p1, plan1)
    print("Original plan:", p1.summary(plan1))

    later = NOW + timedelta(days=2)                   # Wednesday 07:00, nothing was done
    p2 = Problem(tasks, windows, later, quality, ratio)
    kept = [r for r in records if r["start"] >= later]
    no_replan = records_to_plan(p2, kept)
    print("Keep old plan after missing 2 days:", p2.summary(no_replan))
    plan2 = replan(p2, records, "sa", seed=2)
    print("Replanned:", p2.summary(plan2))


if __name__ == "__main__":
    conn = get_connection()
    compare_methods(conn)
    print()
    replan_demo(conn)
    conn.close()