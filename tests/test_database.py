"""Tests for database/schema.sql: the database must refuse impossible values.

Every test uses a throw-away in-memory database built from the real schema file, so the
real studyquest.db is never touched.
"""
import sqlite3

import pytest

from database.db import SCHEMA_PATH

SESSION_COLUMNS = ("student_id, task_id, started_at, planned_minutes, actual_minutes, time_slot, "
                   "length_option, method, units_completed, focus, distractions, energy")


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA_PATH.read_text())        # also turns foreign keys on
    connection.execute("INSERT INTO students (name, is_simulated) VALUES ('Test Student', 1)")
    connection.execute(
        "INSERT INTO tasks (student_id, title, task_type, deadline, estimated_minutes) "
        "VALUES (1, 'Read chapter 1', 'Reading', '2026-03-10T23:00', 90)")
    yield connection
    connection.close()


def good_session():
    """A valid sessions row, as a dict. Tests change one field at a time."""
    return {"student_id": 1, "task_id": 1, "started_at": "2026-03-03T09:00", "planned_minutes": 60,
            "actual_minutes": 55.0, "time_slot": "morning", "length_option": 60,
            "method": "Reading", "units_completed": 0.5, "focus": 4, "distractions": 1, "energy": 3}


def insert_session(conn, **overrides):
    row = {**good_session(), **overrides}
    names = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    conn.execute(f"INSERT INTO sessions ({names}) VALUES ({marks})", tuple(row.values()))


def test_a_valid_session_is_accepted(conn):
    insert_session(conn)
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1


@pytest.mark.parametrize("focus", [0, 6, 9, -1])
def test_focus_outside_1_to_5_is_refused(conn, focus):
    with pytest.raises(sqlite3.IntegrityError):
        insert_session(conn, focus=focus)


@pytest.mark.parametrize("focus", [1, 5])
def test_focus_at_the_limits_is_accepted(conn, focus):
    insert_session(conn, focus=focus)


@pytest.mark.parametrize("slot", ["dawn", "Morning", "", "midnight"])
def test_unknown_time_slot_is_refused(conn, slot):
    with pytest.raises(sqlite3.IntegrityError):
        insert_session(conn, time_slot=slot)


@pytest.mark.parametrize("slot", ["morning", "afternoon", "evening", "night"])
def test_every_real_time_slot_is_accepted(conn, slot):
    insert_session(conn, time_slot=slot)


@pytest.mark.parametrize("length", [0, 25, 45, 120])
def test_unknown_session_length_is_refused(conn, length):
    with pytest.raises(sqlite3.IntegrityError):
        insert_session(conn, length_option=length)


@pytest.mark.parametrize("units", [-0.1, 1.5])
def test_units_completed_outside_0_to_1_is_refused(conn, units):
    with pytest.raises(sqlite3.IntegrityError):
        insert_session(conn, units_completed=units)


def test_negative_distractions_are_refused(conn):
    with pytest.raises(sqlite3.IntegrityError):
        insert_session(conn, distractions=-1)


@pytest.mark.parametrize("energy", [0, 6])
def test_energy_outside_1_to_5_is_refused(conn, energy):
    with pytest.raises(sqlite3.IntegrityError):
        insert_session(conn, energy=energy)


def test_energy_is_optional(conn):
    insert_session(conn, energy=None)


def test_session_for_a_task_that_does_not_exist_is_refused(conn):
    with pytest.raises(sqlite3.IntegrityError):
        insert_session(conn, task_id=999)


def test_session_for_a_student_that_does_not_exist_is_refused(conn):
    with pytest.raises(sqlite3.IntegrityError):
        insert_session(conn, student_id=999)


def test_task_without_a_deadline_is_refused(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO tasks (student_id, title, task_type, estimated_minutes) "
                     "VALUES (1, 'No deadline', 'Reading', 60)")


def test_schema_can_be_applied_twice(conn):
    conn.executescript(SCHEMA_PATH.read_text())               # CREATE TABLE IF NOT EXISTS
    assert conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 1
