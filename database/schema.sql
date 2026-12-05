PRAGMA foreign_keys = ON;

-- Used by the simulator and the evaluation (many simulated students).
-- The app itself uses its own database (ui/database.py); the two do not share data.

CREATE TABLE IF NOT EXISTS students (
    student_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    is_simulated INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id        INTEGER NOT NULL REFERENCES students(student_id),
    title             TEXT NOT NULL,
    task_type         TEXT NOT NULL,              -- one of common.constants.TASK_TYPES
    deadline          TEXT NOT NULL,              -- ISO datetime
    estimated_minutes INTEGER NOT NULL,
    units_total       INTEGER NOT NULL DEFAULT 1,
    units_done        INTEGER NOT NULL DEFAULT 0,
    status            TEXT NOT NULL DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS free_hours (
    free_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL REFERENCES students(student_id),
    day_of_week INTEGER NOT NULL,                 -- 0 = Monday ... 6 = Sunday
    start_time  TEXT NOT NULL,
    end_time    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schedule_blocks (
    block_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id    INTEGER NOT NULL REFERENCES students(student_id),
    task_id       INTEGER NOT NULL REFERENCES tasks(task_id),
    start_time    TEXT NOT NULL,
    end_time      TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'planned', -- planned / done / missed / replaced
    plan_version  INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id        INTEGER NOT NULL REFERENCES students(student_id),
    task_id           INTEGER NOT NULL REFERENCES tasks(task_id),
    block_id          INTEGER REFERENCES schedule_blocks(block_id),
    started_at        TEXT NOT NULL,
    planned_minutes   INTEGER NOT NULL,
    actual_minutes    REAL NOT NULL,
    time_slot         TEXT NOT NULL CHECK (time_slot IN ('morning','afternoon','evening','night')),
    length_option     INTEGER NOT NULL CHECK (length_option IN (30, 60, 90)),
    method            TEXT NOT NULL,              -- one of common.constants.METHODS
    units_completed   REAL NOT NULL CHECK (units_completed BETWEEN 0 AND 1),
    focus             INTEGER NOT NULL CHECK (focus BETWEEN 1 AND 5),
    distractions      INTEGER NOT NULL CHECK (distractions >= 0),   -- a count
    energy            INTEGER CHECK (energy BETWEEN 1 AND 5),
    fruitfulness      REAL,                       -- 0 to 1, from ai_core.fruitfulness_score
    effective_minutes REAL                        -- fruitfulness * actual_minutes
);
