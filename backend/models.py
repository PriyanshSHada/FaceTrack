import os
from dotenv import load_dotenv
import psycopg2
from psycopg2.pool import ThreadedConnectionPool
from psycopg2.extras import RealDictCursor
from pgvector.psycopg2 import register_vector
from contextlib import contextmanager

# Load environment variables from backend/.env file
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

# Initialize global connection pool
try:
    db_pool = ThreadedConnectionPool(
        1, 20,
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        user=os.getenv("DB_USER", "facetrack"),
        password=os.getenv("DB_PASSWORD", "facetrackpassword"),
        dbname=os.getenv("DB_NAME", "facetrackdb")
    )
except psycopg2.Error as e:
    print("Error initializing database connection pool:", e)
    db_pool = None

def init_db():
    with get_db() as conn:
        # Enable pgvector extension
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        
        # cases table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cases (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                created_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'open',
                match_threshold REAL DEFAULT 0.45
            )
        """)
        conn.execute("ALTER TABLE cases ADD COLUMN IF NOT EXISTS match_threshold REAL DEFAULT 0.45;")

        # videos table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS videos (
                id SERIAL PRIMARY KEY,
                filename TEXT NOT NULL,
                storage_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                error_message TEXT,
                duration_seconds REAL,
                total_frames INTEGER,
                processed_frames INTEGER DEFAULT 0,
                cancel_requested BOOLEAN DEFAULT FALSE,
                celery_task_id TEXT,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                file_sha256 TEXT,
                case_id INTEGER REFERENCES cases(id) ON DELETE SET NULL
            )
        """)
        
        # Add column if table already existed before this migration
        conn.execute("ALTER TABLE videos ADD COLUMN IF NOT EXISTS celery_task_id TEXT;")
        conn.execute("ALTER TABLE videos ADD COLUMN IF NOT EXISTS case_id INTEGER REFERENCES cases(id) ON DELETE SET NULL;")
        conn.execute("ALTER TABLE videos ADD COLUMN IF NOT EXISTS faces_detected INTEGER DEFAULT 0;")
        conn.execute("ALTER TABLE videos ADD COLUMN IF NOT EXISTS faces_rejected INTEGER DEFAULT 0;")
        conn.execute("ALTER TABLE videos ADD COLUMN IF NOT EXISTS file_sha256 TEXT;")
        conn.execute("ALTER TABLE videos ADD COLUMN IF NOT EXISTS recording_started_at TIMESTAMP;")
        # Phase 4: enforce valid status values on cases
        conn.execute("""
            DO $$ BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.table_constraints
                    WHERE constraint_name = 'cases_status_check'
                ) THEN
                    ALTER TABLE cases ADD CONSTRAINT cases_status_check
                    CHECK (status IN ('open', 'closed'));
                END IF;
            END $$;
        """)
        
        # reference_images table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reference_images (
                id SERIAL PRIMARY KEY,
                video_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                storage_path TEXT NOT NULL,
                embedding vector(512) NOT NULL,
                case_id INTEGER REFERENCES cases(id) ON DELETE SET NULL,
                FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
            )
        """)
        conn.execute("ALTER TABLE reference_images ADD COLUMN IF NOT EXISTS case_id INTEGER REFERENCES cases(id) ON DELETE SET NULL;")
        
        # matches table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS matches (
                id SERIAL PRIMARY KEY,
                video_id INTEGER NOT NULL,
                reference_image_id INTEGER NOT NULL,
                frame_timestamp REAL NOT NULL,
                confidence_pct REAL NOT NULL,
                thumbnail_path TEXT NOT NULL,
                verification_status TEXT DEFAULT 'unverified',
                verified_by TEXT,
                verified_at TIMESTAMP,
                quality_score REAL,
                embedding vector(512),
                FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE,
                FOREIGN KEY (reference_image_id) REFERENCES reference_images(id) ON DELETE CASCADE
            )
        """)
        conn.execute("ALTER TABLE matches ADD COLUMN IF NOT EXISTS quality_score REAL;")
        conn.execute("ALTER TABLE matches ADD COLUMN IF NOT EXISTS embedding vector(512);")
        
        # audit_log table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id SERIAL PRIMARY KEY,
                case_id INTEGER REFERENCES cases(id) ON DELETE SET NULL,
                video_id INTEGER REFERENCES videos(id) ON DELETE SET NULL,
                action TEXT NOT NULL,
                actor TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                metadata JSONB
            )
        """)
        
        # append-only trigger
        conn.execute("""
            CREATE OR REPLACE FUNCTION prevent_audit_log_modification()
            RETURNS TRIGGER AS $$
            BEGIN
                RAISE EXCEPTION 'audit_log is an append-only table. UPDATE and DELETE are strictly prohibited.';
            END;
            $$ LANGUAGE plpgsql;
        """)

        conn.execute("""
            DROP TRIGGER IF EXISTS enforce_append_only_audit_log ON audit_log;
            CREATE TRIGGER enforce_append_only_audit_log
            BEFORE UPDATE OR DELETE ON audit_log
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_modification();
        """)
        
        conn.commit()

class DBWrapper:
    def __init__(self, conn):
        self.conn = conn
    def execute(self, query, params=None):
        cursor = self.conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(query, params)
        return cursor
    def commit(self):
        self.conn.commit()

@contextmanager
def get_db():
    if not db_pool:
        raise Exception("Database connection pool is not initialized")
    
    conn = db_pool.getconn()
    
    # Register vector to return numpy arrays for embedding columns
    try:
        register_vector(conn)
    except psycopg2.ProgrammingError:
        pass # The vector extension might not be created yet during init_db
        
    try:
        yield DBWrapper(conn)
    finally:
        try:
            conn.rollback()
        except Exception:
            pass
        db_pool.putconn(conn)

if __name__ == "__main__":
    init_db()
