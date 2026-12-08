"""Схема SQLite, сид довідників і з'єднання (docs/architecture.md, розд. 1)."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS volunteers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cats (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    availability TEXT NOT NULL CHECK (availability IN ('AVAILABLE', 'UNAVAILABLE'))
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    applicant_name TEXT NOT NULL,
    applicant_phone TEXT NOT NULL,
    applicant_email TEXT NOT NULL,
    applicant_address TEXT NOT NULL,
    animal_care_experience TEXT NOT NULL CHECK (animal_care_experience IN ('NONE', 'GENERAL', 'CATS')),
    animal_care_experience_details TEXT NOT NULL DEFAULT '',
    has_other_pets INTEGER NOT NULL CHECK (has_other_pets IN (0, 1)),
    other_pets_details TEXT NOT NULL DEFAULT '',
    applicant_comment TEXT NOT NULL DEFAULT '',
    cat_id INTEGER REFERENCES cats(id),
    status TEXT NOT NULL CHECK (status IN
        ('SUBMITTED', 'INTERVIEW', 'APPROVED', 'ADOPTED', 'REJECTED', 'CANCELLED')),
    priority TEXT NOT NULL CHECK (priority IN ('NORMAL', 'HIGH')),
    assigned_volunteer_id INTEGER REFERENCES volunteers(id),
    rejection_reason TEXT,
    cancellation_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS application_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id),
    author_id INTEGER NOT NULL REFERENCES volunteers(id),
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS application_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id),
    event_type TEXT NOT NULL CHECK (event_type IN ('STATUS_CHANGED', 'ASSIGNED', 'PRIORITY_CHANGED')),
    source TEXT NOT NULL CHECK (source IN ('APPLICANT', 'VOLUNTEER', 'SYSTEM')),
    actor_id INTEGER REFERENCES volunteers(id),
    old_value TEXT,
    new_value TEXT NOT NULL,
    details TEXT,
    created_at TEXT NOT NULL
);
"""

VOLUNTEERS = [(1, "Volunteer A"), (2, "Volunteer B")]
CATS = [
    (1, "CAT-001", "Мурчик", "AVAILABLE"),
    (2, "CAT-002", "Луна", "AVAILABLE"),
    (3, "CAT-003", "Сірко", "UNAVAILABLE"),
    (4, "CAT-004", "Плюша", "UNAVAILABLE"),
]
VOLUNTEER_IDS = frozenset(v[0] for v in VOLUNTEERS)
CAT_IDS = frozenset(c[0] for c in CATS)


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=10, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: str) -> None:
    """Створює таблиці й довідники. Повторний виклик нічого не дублює і не стирає."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.executemany("INSERT OR IGNORE INTO volunteers (id, name) VALUES (?, ?)", VOLUNTEERS)
        conn.executemany(
            "INSERT OR IGNORE INTO cats (id, code, name, availability) VALUES (?, ?, ?, ?)", CATS
        )
    finally:
        conn.close()


@contextmanager
def transaction(db_path: str):
    """Одна транзакція BEGIN IMMEDIATE: COMMIT при успіху, ROLLBACK при будь-якому винятку."""
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")
    finally:
        conn.close()


@contextmanager
def reader(db_path: str):
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()
