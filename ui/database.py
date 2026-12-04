"""
database.py  -  the SQLite "save file" of StudyQuest.

Tables
  goals      what the student wants to finish (units, deadline, estimate)
  sessions   every study session + its 10-second check-in + score + XP
  plans      the blocks of the weekly timetable
  bonus_xp   extra XP (claimed daily quests)
  profile    small key/value settings (name, avatar, free hours...)

Rules of the road:
  * Every function opens and closes its own connection (Streamlit re-runs the
    script in different threads, so one shared connection would break).
  * Rows are returned as plain dicts.
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from ui import config

ROOT = Path(__file__).resolve().parent.parent
# You can move the save file by setting the STUDYQUEST_DB environment variable.
DB_PATH = Path(os.environ.get("STUDYQUEST_DB", ROOT / "data" / "studyquest.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS goals (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    title        TEXT NOT NULL,
    task_type    TEXT NOT NULL,
    units_total  INTEGER NOT NULL,
    units_done   INTEGER NOT NULL DEFAULT 0,
    unit_label   TEXT NOT NULL DEFAULT 'units',
    deadline     TEXT NOT NULL,              -- 'YYYY-MM-DD'
    est_hours    REAL NOT NULL,              -- the student's own estimate
    completed    INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id      INTEGER,
    started_at   TEXT NOT NULL,              -- ISO 'YYYY-MM-DDTHH:MM:SS'
    minutes      REAL NOT NULL,
    units_done   INTEGER NOT NULL DEFAULT 0,
    focus        INTEGER NOT NULL,           -- 1..5
    distractions INTEGER NOT NULL DEFAULT 0,
    energy       INTEGER NOT NULL,           -- 1..5
    method       TEXT NOT NULL DEFAULT 'Reading',
    score        REAL NOT NULL,              -- fruitfulness 0..100
    xp           INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS plans (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    day        TEXT NOT NULL,                -- 'YYYY-MM-DD'
    start_min  INTEGER NOT NULL,             -- minutes after midnight
    minutes    INTEGER NOT NULL,
    goal_id    INTEGER,
    reason     TEXT NOT NULL DEFAULT '',
    done       INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bonus_xp (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    day    TEXT NOT NULL,
    source TEXT NOT NULL,
    xp     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS profile (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


@contextmanager
def connect():
    """Open the database, commit on success, always close."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def init_db():
    """Create the tables if they do not exist yet (safe to call every run)."""
    with connect() as conn:
        conn.executescript(SCHEMA)


# --------------------------------------------------------------- goals ----
def add_goal(title, task_type, units_total, unit_label, deadline, est_hours):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO goals (title, task_type, units_total, unit_label, deadline,"
            " est_hours, created_at) VALUES (?,?,?,?,?,?,?)",
            (title.strip(), task_type, int(units_total), unit_label.strip() or "units",
             str(deadline), float(est_hours), datetime.now().isoformat(timespec="seconds")),
        )
        return cur.lastrowid


def get_goals():
    """All goals, soonest deadline first (finished goals go last)."""
    with connect() as conn:
        return _rows(conn, "SELECT * FROM goals ORDER BY completed, deadline, id")


def add_units(goal_id, n, allow_complete=True):
    """Add finished units to a goal; marks it completed when all units are done."""
    if not goal_id or n <= 0:
        return
    with connect() as conn:
        row = conn.execute("SELECT units_total, units_done FROM goals WHERE id=?",
                           (goal_id,)).fetchone()
        if row is None:
            return
        cap = row["units_total"] if allow_complete else max(row["units_total"] - 1, 0)
        new_done = min(row["units_done"] + int(n), cap)
        conn.execute("UPDATE goals SET units_done=?, completed=? WHERE id=?",
                     (new_done, 1 if new_done >= row["units_total"] else 0, goal_id))


def complete_goal(goal_id):
    with connect() as conn:
        conn.execute("UPDATE goals SET units_done=units_total, completed=1 WHERE id=?",
                     (goal_id,))


def delete_goal(goal_id):
    with connect() as conn:
        conn.execute("UPDATE sessions SET goal_id=NULL WHERE goal_id=?", (goal_id,))
        conn.execute("DELETE FROM plans WHERE goal_id=?", (goal_id,))
        conn.execute("DELETE FROM goals WHERE id=?", (goal_id,))


# ------------------------------------------------------------ sessions ----
def add_session(goal_id, started_at, minutes, units_done, focus, distractions,
                energy, method, score, xp):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO sessions (goal_id, started_at, minutes, units_done, focus,"
            " distractions, energy, method, score, xp) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (goal_id, started_at, float(minutes), int(units_done), int(focus),
             int(distractions), int(energy), method, float(score), int(xp)),
        )
        return cur.lastrowid


def get_sessions():
    """
    Every session, oldest first. Each row also carries `goal_title` and
    `task_type` from its goal (None if the goal was deleted).
    """
    with connect() as conn:
        return _rows(
            conn,
            "SELECT s.*, g.title AS goal_title, g.task_type AS task_type "
            "FROM sessions s LEFT JOIN goals g ON g.id = s.goal_id "
            "ORDER BY s.started_at, s.id",
        )


# --------------------------------------------------------------- plans ----
def save_plan(blocks):
    """Replace the whole timetable with `blocks` (list of dicts)."""
    with connect() as conn:
        conn.execute("DELETE FROM plans")
        conn.executemany(
            "INSERT INTO plans (day, start_min, minutes, goal_id, reason) VALUES (?,?,?,?,?)",
            [(b["day"], b["start_min"], b["minutes"], b.get("goal_id"), b.get("reason", ""))
             for b in blocks],
        )


def get_plan():
    with connect() as conn:
        return _rows(
            conn,
            "SELECT p.*, g.title AS goal_title, g.task_type AS task_type "
            "FROM plans p LEFT JOIN goals g ON g.id = p.goal_id "
            "ORDER BY p.day, p.start_min",
        )


def set_block_done(block_id, done=True):
    with connect() as conn:
        conn.execute("UPDATE plans SET done=? WHERE id=?", (1 if done else 0, block_id))


# ------------------------------------------------------------ bonus XP ----
def add_bonus_xp(day, source, xp):
    with connect() as conn:
        conn.execute("INSERT INTO bonus_xp (day, source, xp) VALUES (?,?,?)",
                     (str(day), source, int(xp)))


def bonus_totals():
    """Returns (total bonus xp, number of claimed quests)."""
    with connect() as conn:
        row = conn.execute("SELECT COALESCE(SUM(xp),0) AS t, COUNT(*) AS n FROM bonus_xp").fetchone()
        return int(row["t"]), int(row["n"])


def claimed_quests(day):
    """Set of quest ids already claimed on `day`."""
    with connect() as conn:
        rows = conn.execute("SELECT source FROM bonus_xp WHERE day=?", (str(day),)).fetchall()
        return {r["source"].replace("quest:", "") for r in rows}


# ------------------------------------------------------------- profile ----
def get_profile():
    """Profile with defaults filled in."""
    prof = {"name": "Hero", "avatar": config.AVATARS[0],
            "daily_target": str(config.DEFAULT_DAILY_TARGET_MIN),
            "availability": json.dumps(config.DEFAULT_AVAILABILITY)}
    with connect() as conn:
        for r in conn.execute("SELECT key, value FROM profile").fetchall():
            prof[r["key"]] = r["value"]
    return prof


def set_profile(**items):
    with connect() as conn:
        for k, v in items.items():
            conn.execute("INSERT OR REPLACE INTO profile (key, value) VALUES (?,?)", (k, str(v)))


# --------------------------------------------------------------- reset ----
def reset_all():
    """Wipe everything (used by the red button in Hero Camp)."""
    with connect() as conn:
        for table in ("goals", "sessions", "plans", "bonus_xp", "profile"):
            conn.execute(f"DELETE FROM {table}")
