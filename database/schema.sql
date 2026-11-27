PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS students (
    student_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    is_simulated INTEGER NOT NULL DEFAULT 0,      -- 1 for simulator students
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id        INTEGER NOT NULL REFERENCES students(student_id),
    title             TEXT NOT NULL,
    task_type         TEXT NOT NULL,              -- e.g. reading, problem_solving
    deadline          TEXT NOT NULL,              -- ISO datetime
    estimated_minutes INTEGER NOT NULL,
    units_total       INTEGER NOT NULL DEFAULT 1,
    units_done        INTEGER NOT NULL DEFAULT 0,
    status            TEXT NOT NULL DEFAULT 'pending'  -- pending / done
);

CREATE TABLE IF NOT EXISTS free_hours (
    free_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL REFERENCES students(student_id),
    day_of_week INTEGER NOT NULL,                 -- 0 = Monday ... 6 = Sunday
    start_time  TEXT NOT NULL,                    -- 'HH:MM'
    end_time    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schedule_blocks (
    block_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id    INTEGER NOT NULL REFERENCES students(student_id),
    task_id       INTEGER NOT NULL REFERENCES tasks(task_id),
    start_time    TEXT NOT NULL,
    end_time      TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'planned', -- planned / done / missed / replaced
    plan_version  INTEGER NOT NULL DEFAULT 1       -- increases each replan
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
    units_completed   REAL NOT NULL CHECK (units_completed BETWEEN 0 AND 1),   -- O
    focus             INTEGER NOT NULL CHECK (focus BETWEEN 1 AND 5),          -- f
    distractions      REAL NOT NULL CHECK (distractions IN (0, 0.5, 1)),       -- d
    energy            INTEGER CHECK (energy BETWEEN 1 AND 5),                  -- context only
    fruitfulness      REAL,                                                    -- F
    effective_minutes REAL                                                     -- F * actual
);

-- Technique A: time calibration, one row per student per task type
CREATE TABLE IF NOT EXISTS time_estimates (
    student_id  INTEGER NOT NULL REFERENCES students(student_id),
    task_type   TEXT NOT NULL,
    ratio       REAL NOT NULL DEFAULT 1.0,        -- actual / planned adjustment
    n_sessions  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (student_id, task_type)
);

-- Technique B: 12 bandit arms (4 slots x 3 lengths) per student
CREATE TABLE IF NOT EXISTS slot_stats (
    student_id    INTEGER NOT NULL REFERENCES students(student_id),
    time_slot     TEXT NOT NULL,
    length_option INTEGER NOT NULL,
    alpha         REAL NOT NULL DEFAULT 1.0,
    beta          REAL NOT NULL DEFAULT 1.0,
    n_sessions    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (student_id, time_slot, length_option)
);

-- Gamification
CREATE TABLE IF NOT EXISTS student_stats (
    student_id   INTEGER PRIMARY KEY REFERENCES students(student_id),
    xp           INTEGER NOT NULL DEFAULT 0,
    level        INTEGER NOT NULL DEFAULT 1,
    streak_days  INTEGER NOT NULL DEFAULT 0,
    last_study_date TEXT
);