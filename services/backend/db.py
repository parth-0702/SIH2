"""
db.py — SQLite schema initialisation and query helpers.
"""
import sqlite3
import contextlib
from config import DB_PATH


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextlib.contextmanager
def db():
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            username    TEXT NOT NULL UNIQUE,
            password    TEXT NOT NULL,
            role        TEXT NOT NULL CHECK(role IN ('health_worker','doctor')),
            place_name  TEXT NOT NULL,
            latitude    REAL NOT NULL,
            longitude   REAL NOT NULL,
            created_at  TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS cases (
            id                  TEXT PRIMARY KEY,
            health_worker_id    INTEGER NOT NULL REFERENCES users(id),
            assigned_doctor_id  INTEGER NOT NULL REFERENCES users(id),
            routing_note        TEXT,
            patient_name        TEXT NOT NULL,
            patient_mobile      TEXT NOT NULL,
            patient_place       TEXT NOT NULL,
            patient_age         INTEGER NOT NULL,
            diabetes_duration   INTEGER,
            image_path          TEXT NOT NULL,
            heatmap_path        TEXT,
            qc_blur             REAL,
            qc_brightness       REAL,
            qc_circle           REAL,
            qc_passed           INTEGER NOT NULL DEFAULT 0,
            qc_message          TEXT,
            ai_grade            INTEGER,
            ai_confidence       REAL,
            doctor_grade        INTEGER,
            doctor_note         TEXT,
            referral_note       TEXT,
            status              TEXT NOT NULL DEFAULT 'Pending'
                                    CHECK(status IN ('Pending','Reviewed','Referred')),
            urgent              INTEGER NOT NULL DEFAULT 0,
            simulated           INTEGER NOT NULL DEFAULT 0,
            submitted_at        TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at          TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS case_events (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id     TEXT NOT NULL REFERENCES cases(id),
            actor_id    INTEGER REFERENCES users(id),
            event_type  TEXT NOT NULL,
            detail      TEXT,
            created_at  TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """)
        columns = {r[1] for r in conn.execute("PRAGMA table_info(cases)")}
        if "consent_at" not in columns:
            conn.execute("ALTER TABLE cases ADD COLUMN consent_at TEXT")
        user_columns = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
        for column in ("city", "region", "specialty", "contact_phone"):
            if column not in user_columns:
                conn.execute(f"ALTER TABLE users ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
