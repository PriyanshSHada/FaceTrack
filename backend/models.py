import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("FACETRACK_DATA_DIR", BASE_DIR / "data")).expanduser()
DATABASE_PATH = DATA_DIR / "facetrack.sqlite3"


class CursorWrapper:
    def __init__(self, cursor):
        self.cursor = cursor

    def fetchone(self):
        row = self.cursor.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(row) for row in self.cursor.fetchall()]


class DBWrapper:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, query, params=None):
        query = re.sub(r"\s+FOR UPDATE\b", "", query, flags=re.IGNORECASE)
        query = re.sub(r"::\s*vector\b", "", query, flags=re.IGNORECASE)
        query = re.sub(r"::\s*int\[\]", "", query, flags=re.IGNORECASE)
        query = query.replace("%s", "?")
        return CursorWrapper(self.conn.execute(query, params or ()))

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()


def init_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=30)
    try:
        connection.execute("PRAGMA journal_mode = WAL")
    finally:
        connection.close()

    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                created_by TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'open' CHECK (status IN ('open', 'closed')),
                match_threshold REAL DEFAULT 0.45
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS videos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                storage_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                error_message TEXT,
                duration_seconds REAL,
                total_frames INTEGER,
                processed_frames INTEGER DEFAULT 0,
                cancel_requested INTEGER DEFAULT 0,
                uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                file_sha256 TEXT,
                case_id INTEGER REFERENCES cases(id) ON DELETE SET NULL,
                faces_detected INTEGER DEFAULT 0,
                faces_rejected INTEGER DEFAULT 0,
                recording_started_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reference_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                filename TEXT NOT NULL,
                storage_path TEXT NOT NULL,
                embedding TEXT NOT NULL,
                case_id INTEGER REFERENCES cases(id) ON DELETE SET NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                reference_image_id INTEGER NOT NULL REFERENCES reference_images(id) ON DELETE CASCADE,
                frame_timestamp REAL NOT NULL,
                confidence_pct REAL NOT NULL,
                thumbnail_path TEXT NOT NULL,
                verification_status TEXT DEFAULT 'unverified',
                verified_by TEXT,
                verified_at TEXT,
                quality_score REAL,
                embedding TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id INTEGER,
                video_id INTEGER,
                action TEXT NOT NULL,
                actor TEXT,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT
            )
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_audit_log_update
            BEFORE UPDATE ON audit_log
            BEGIN
                SELECT RAISE(ABORT, 'audit_log is append-only');
            END
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_audit_log_delete
            BEFORE DELETE ON audit_log
            BEGIN
                SELECT RAISE(ABORT, 'audit_log is append-only');
            END
        """)
        conn.commit()


@contextmanager
def get_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    try:
        yield DBWrapper(connection)
    finally:
        connection.close()
