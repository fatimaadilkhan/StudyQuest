from datetime import datetime, timedelta

from planner.core import Task


def load_windows(conn, student_id):
    windows = {}
    rows = conn.execute(
        "SELECT day_of_week, start_time, end_time FROM free_hours WHERE student_id = ?",
        (student_id,))
    for r in rows:
        windows.setdefault(r["day_of_week"], []).append((r["start_time"], r["end_time"]))
    return windows


def estimate_quality(conn, student_id):
    """Returns quality(slot, length) in (0, 1], where the student's best arm is 1.0.
    Uses Fatima's slot_stats if filled in, otherwise the student's own session history."""
    rows = conn.execute(
        "SELECT time_slot, length_option, alpha, beta FROM slot_stats WHERE student_id = ?",
        (student_id,)).fetchall()
    if rows:
        arms = {(r["time_slot"], r["length_option"]): r["alpha"] / (r["alpha"] + r["beta"])
                for r in rows}
    else:
        rows = conn.execute(
            "SELECT time_slot, length_option, AVG(fruitfulness) AS m FROM sessions "
            "WHERE student_id = ? GROUP BY time_slot, length_option", (student_id,)).fetchall()
        arms = {(r["time_slot"], r["length_option"]): r["m"] for r in rows}
    if not arms:
        return lambda slot, length: 0.7
    best = max(arms.values())
    avg = sum(arms.values()) / len(arms)
    return lambda slot, length: max(0.05, arms.get((slot, length), avg) / best)


def load_time_ratio(conn, student_id):
    ratios = {r["task_type"]: r["ratio"] for r in conn.execute(
        "SELECT task_type, ratio FROM time_estimates WHERE student_id = ?", (student_id,))}
    return lambda task_type: ratios.get(task_type, 1.0)


def load_tasks(conn, student_id, now):
    tasks = []
    rows = conn.execute(
        "SELECT * FROM tasks WHERE student_id = ? AND status = 'pending'", (student_id,))
    for r in rows:
        deadline = datetime.fromisoformat(r["deadline"])
        if deadline <= now:
            continue
        left = 1 - r["units_done"] / max(1, r["units_total"])
        tasks.append(Task(r["task_id"], r["task_type"], deadline, r["estimated_minutes"] * left))
    return tasks


def save_plan(conn, student_id, records, now, version):
    """Old planned blocks from `now` onward become 'replaced'; the new plan is inserted."""
    stamp = now.isoformat(timespec="minutes")
    conn.execute(
        "UPDATE schedule_blocks SET status = 'replaced' "
        "WHERE student_id = ? AND status = 'planned' AND start_time >= ?", (student_id, stamp))
    for r in records:
        end = r["start"] + timedelta(minutes=r["length"])
        conn.execute(
            "INSERT INTO schedule_blocks (student_id, task_id, start_time, end_time, "
            "status, plan_version) VALUES (?, ?, ?, ?, 'planned', ?)",
            (student_id, r["task_id"], r["start"].isoformat(timespec="minutes"),
             end.isoformat(timespec="minutes"), version))