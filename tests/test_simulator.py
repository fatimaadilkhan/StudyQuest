"""Tests for simulator/profiles.py and simulator/simulate.py: reproducible simulated students.

Nothing here calls simulator.simulate.main(), because that deletes and rebuilds the real
database file. Students are written to a throw-away in-memory database instead.
"""
import sqlite3

import numpy as np
import pytest

from common.constants import METHODS, SESSION_LENGTHS, TASK_TYPES, TIME_SLOTS
from database.db import SCHEMA_PATH
from simulator.profiles import generate_profiles
from simulator.simulate import simulate_session, simulate_student


def new_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_PATH.read_text())
    return conn


def simulated_rows(seed, n_students=3, weeks=3):
    """Everything the simulator writes for a few students, as plain tuples."""
    conn = new_conn()
    rng = np.random.default_rng(seed)
    for profile in generate_profiles(n_students, seed):
        simulate_student(conn, profile, rng, weeks)
    conn.commit()
    return {table: [tuple(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY 1")]
            for table in ("students", "tasks", "free_hours", "schedule_blocks", "sessions")}


def test_same_seed_gives_the_same_students():
    assert generate_profiles(20, 42) == generate_profiles(20, 42)


def test_different_seed_gives_different_students():
    assert generate_profiles(5, 1) != generate_profiles(5, 2)


def test_profiles_are_within_their_documented_ranges():
    profiles = generate_profiles(20, 42)
    assert len(profiles) == 20
    assert len({p.name for p in profiles}) == 20
    for p in profiles:
        assert set(p.slot_quality) == set(TIME_SLOTS)
        assert set(p.length_quality) == set(SESSION_LENGTHS)
        assert set(p.method_quality) == set(METHODS)
        assert set(p.time_factor) == set(TASK_TYPES)
        assert all(0 < q <= 1 for q in (*p.slot_quality.values(), *p.length_quality.values(),
                                        *p.method_quality.values()))
        assert all(0.8 <= f <= 1.5 for f in p.time_factor.values())
        assert 0.05 <= p.miss_prob <= 0.25


def test_same_seed_gives_the_same_session():
    profile = generate_profiles(1, 3)[0]
    first = simulate_session(profile, "Reading", "morning", 60, np.random.default_rng(9))
    second = simulate_session(profile, "Reading", "morning", 60, np.random.default_rng(9))
    assert first == second


@pytest.mark.parametrize("slot", TIME_SLOTS)
@pytest.mark.parametrize("length", SESSION_LENGTHS)
def test_simulated_sessions_have_valid_values(slot, length):
    profile = generate_profiles(1, 5)[0]
    rng = np.random.default_rng(0)
    for _ in range(25):
        r = simulate_session(profile, "Coding", slot, length, rng)
        assert 0 <= r["units_completed"] <= 1
        assert 1 <= r["focus"] <= 5 and 1 <= r["energy"] <= 5
        assert r["distractions"] >= 0
        assert 0 <= r["fruitfulness"] <= 1
        assert 10 <= r["actual_minutes"] <= length * 1.3
        assert r["effective_minutes"] == pytest.approx(r["fruitfulness"] * r["actual_minutes"])
        assert r["method"] in METHODS


def test_same_seed_gives_the_same_database_rows():
    assert simulated_rows(7) == simulated_rows(7)


def test_different_seed_gives_different_database_rows():
    assert simulated_rows(7)["sessions"] != simulated_rows(8)["sessions"]


def test_simulated_data_passes_every_database_rule():
    """simulate_student inserts into the real schema; any value the database refuses would raise."""
    rows = simulated_rows(42, n_students=4, weeks=4)
    assert len(rows["students"]) == 4
    assert len(rows["tasks"]) == 4 * 4 * 2                       # 2 new tasks a week
    assert len(rows["sessions"]) > 0
    assert len(rows["schedule_blocks"]) >= len(rows["sessions"])  # missed blocks have no session
