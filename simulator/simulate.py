import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

# make `database` and `simulator` importable when running this file directly
sys.path.append(str(Path(__file__).resolve().parent.parent))

from database.db import DB_PATH, get_connection, init_db
from simulator.profiles import (LENGTHS, SLOT_WINDOWS, TASK_TYPES, TIME_SLOTS,
                                generate_profiles)

START_DATE = datetime(2026, 1, 5)  # a Monday


def fruitfulness(units, focus, distractions):
    """F = 0.5*O + 0.3*(f-1)/4 + 0.2*(1-d). Replace with Fatima's version once it exists."""
    return 0.5 * units + 0.3 * (focus - 1) / 4 + 0.2 * (1 - distractions)


def simulate_session(profile, task_type, time_slot, length, rng):
    """What would one session look like for this student? No database involved,
    so experiments (e.g. Thompson sampling) can call this directly."""
    quality = profile.slot_quality[time_slot] * profile.length_quality[length]

    actual = float(np.clip(length * rng.normal(0.95, profile.overrun_sd), 10, length * 1.3))
    needed = length * profile.time_factor[task_type]
    units = float(min(1.0, actual * quality / needed))

    focus = int(np.clip(round(profile.base_focus + 2.5 * (quality - 0.6) + rng.normal(0, 0.6)), 1, 5))
    probs = [quality, (1 - quality) * 0.6, (1 - quality) * 0.4]
    distractions = float(rng.choice([0, 0.5, 1], p=probs))
    energy = int(np.clip(round(profile.base_energy + rng.normal(0, 0.8)), 1, 5))

    f = fruitfulness(units, focus, distractions)
    return {
        "actual_minutes": actual,
        "units_completed": units,
        "focus": focus,
        "distractions": distractions,
        "energy": energy,
        "fruitfulness": f,
        "effective_minutes": f * actual,
    }


def simulate_student(conn, profile, rng, weeks=8):
    sid = conn.execute(
        "INSERT INTO students (name, is_simulated) VALUES (?, 1)", (profile.name,)
    ).lastrowid
    conn.execute("INSERT INTO student_stats (student_id) VALUES (?)", (sid,))

    # free hours: 2-4 of the 4 slots on each day of the week
    free = {}
    for day in range(7):
        n_slots = int(rng.integers(2, 5))
        free[day] = [str(s) for s in rng.choice(TIME_SLOTS, size=n_slots, replace=False)]
        for s in free[day]:
            start, end = SLOT_WINDOWS[s]
            conn.execute(
                "INSERT INTO free_hours (student_id, day_of_week, start_time, end_time) "
                "VALUES (?, ?, ?, ?)", (sid, day, start, end))

    tasks = []
    for week in range(weeks):
        week_start = START_DATE + timedelta(weeks=week)

        # 2 new tasks at the start of each week
        for n in range(2):
            ttype = str(rng.choice(TASK_TYPES))
            est = int(rng.choice([60, 90, 120]))
            deadline = week_start + timedelta(days=int(rng.integers(5, 11)), hours=23)
            tid = conn.execute(
                "INSERT INTO tasks (student_id, title, task_type, deadline, "
                "estimated_minutes, units_total) VALUES (?, ?, ?, ?, ?, ?)",
                (sid, f"Week {week + 1} {ttype} task {n + 1}", ttype,
                 deadline.isoformat(timespec="minutes"), est, max(1, est // 30)),
            ).lastrowid
            tasks.append({"id": tid, "type": ttype, "est": est,
                          "deadline": deadline, "progress": 0.0})

        for d in range(7):
            day = week_start + timedelta(days=d)
            attempts = int(rng.choice([0, 1, 2], p=[0.2, 0.5, 0.3]))
            for _ in range(attempts):
                pending = [t for t in tasks if t["progress"] < 1 and t["deadline"] > day]
                if not pending:
                    break
                task = min(pending, key=lambda t: t["deadline"])  # earliest deadline first
                slot = str(rng.choice(free[day.weekday()]))
                length = int(rng.choice(LENGTHS))

                h, m = map(int, SLOT_WINDOWS[slot][0].split(":"))
                start = day.replace(hour=h, minute=m) + timedelta(minutes=int(rng.integers(0, 61)))
                end = start + timedelta(minutes=length)
                missed = rng.random() < profile.miss_prob

                block_id = conn.execute(
                    "INSERT INTO schedule_blocks (student_id, task_id, start_time, end_time, status) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (sid, task["id"], start.isoformat(timespec="minutes"),
                     end.isoformat(timespec="minutes"), "missed" if missed else "done"),
                ).lastrowid
                if missed:
                    continue

                r = simulate_session(profile, task["type"], slot, length, rng)
                conn.execute(
                    "INSERT INTO sessions (student_id, task_id, block_id, started_at, "
                    "planned_minutes, actual_minutes, time_slot, length_option, "
                    "units_completed, focus, distractions, energy, fruitfulness, "
                    "effective_minutes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (sid, task["id"], block_id, start.isoformat(timespec="minutes"),
                     length, r["actual_minutes"], slot, length, r["units_completed"],
                     r["focus"], r["distractions"], r["energy"],
                     r["fruitfulness"], r["effective_minutes"]))
                task["progress"] += r["units_completed"] * length / task["est"]

    for t in tasks:
        done = t["progress"] >= 1
        conn.execute(
            "UPDATE tasks SET units_done = ?, status = ? WHERE task_id = ?",
            (min(int(t["progress"] * max(1, t["est"] // 30)), max(1, t["est"] // 30)),
             "done" if done else "pending", t["id"]))


def main(n_students=20, weeks=8, seed=42):
    if DB_PATH.exists():
        DB_PATH.unlink()  # start fresh every run
    init_db()
    rng = np.random.default_rng(seed)
    profiles = generate_profiles(n_students, seed)

    conn = get_connection()
    for p in profiles:
        simulate_student(conn, p, rng, weeks)
    conn.commit()

    q = lambda sql: conn.execute(sql).fetchone()[0]
    print("students:        ", q("SELECT COUNT(*) FROM students"))
    print("tasks:           ", q("SELECT COUNT(*) FROM tasks"))
    print("tasks finished:  ", q("SELECT COUNT(*) FROM tasks WHERE status='done'"))
    print("planned blocks:  ", q("SELECT COUNT(*) FROM schedule_blocks"))
    print("missed blocks:   ", q("SELECT COUNT(*) FROM schedule_blocks WHERE status='missed'"))
    print("sessions:        ", q("SELECT COUNT(*) FROM sessions"))
    print("average F:       ", round(q("SELECT AVG(fruitfulness) FROM sessions"), 3))
    conn.close()


if __name__ == "__main__":
    main()