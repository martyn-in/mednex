"""SQLAlchemy engine and session management for SQLite."""

from __future__ import annotations

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.app.config import settings

settings.DATA_DIR.mkdir(parents=True, exist_ok=True)

is_sqlite = settings.DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}
engine_kwargs = {
    "connect_args": connect_args,
    "pool_pre_ping": True,
    "future": True,
}
if not is_sqlite:
    engine_kwargs["pool_recycle"] = 300

engine = create_engine(settings.DATABASE_URL, **engine_kwargs)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_sqlite_migrations() -> None:
    """Upgrade pre-existing local SQLite schemas cleanly for multi-role RBAC & pre-triage reception queue."""
    if not settings.DATABASE_URL.startswith("sqlite"):
        return
    with engine.begin() as conn:
        ua_row = conn.execute(
            text("SELECT sql FROM sqlite_master WHERE type='table' AND name='user_accounts'")
        ).fetchone()
        if ua_row and ua_row[0]:
            cols = {r[1] for r in conn.execute(text("PRAGMA table_info(user_accounts)")).fetchall()}
            alter_stmts = []
            if "staff_id" not in cols:
                alter_stmts.append("ALTER TABLE user_accounts ADD COLUMN staff_id VARCHAR(40)")
            if "email" not in cols:
                alter_stmts.append("ALTER TABLE user_accounts ADD COLUMN email VARCHAR(120)")
            if "organization" not in cols:
                alter_stmts.append("ALTER TABLE user_accounts ADD COLUMN organization VARCHAR(140) NOT NULL DEFAULT 'MedNex General Hospital'")
            if "assigned_departments" not in cols:
                alter_stmts.append("ALTER TABLE user_accounts ADD COLUMN assigned_departments JSON NOT NULL DEFAULT '[]'")
            if "is_demo_account" not in cols:
                alter_stmts.append("ALTER TABLE user_accounts ADD COLUMN is_demo_account BOOLEAN NOT NULL DEFAULT 0")
            for stmt in alter_stmts:
                conn.execute(text(stmt))
            if "'reception'" not in ua_row[0]:
                # Rebuild table with updated check constraint while preserving accounts
                conn.execute(text("PRAGMA foreign_keys=OFF"))
                conn.execute(text("""
                    CREATE TABLE user_accounts_new (
                        id INTEGER NOT NULL PRIMARY KEY,
                        username VARCHAR(64) NOT NULL UNIQUE,
                        staff_id VARCHAR(40) UNIQUE,
                        email VARCHAR(120) UNIQUE,
                        full_name VARCHAR(120) NOT NULL,
                        role VARCHAR(32) NOT NULL,
                        organization VARCHAR(140) NOT NULL DEFAULT 'MedNex General Hospital',
                        assigned_departments JSON NOT NULL DEFAULT '[]',
                        is_demo_account BOOLEAN NOT NULL DEFAULT 0,
                        password_hash VARCHAR(256) NOT NULL,
                        is_active BOOLEAN NOT NULL DEFAULT 1,
                        created_at DATETIME NOT NULL,
                        CONSTRAINT ck_user_role CHECK (role IN ('nurse', 'doctor', 'admin', 'reception'))
                    )
                """))
                conn.execute(text("""
                    INSERT INTO user_accounts_new (id, username, staff_id, email, full_name, role, organization, assigned_departments, is_demo_account, password_hash, is_active, created_at)
                    SELECT id, username, staff_id, email, full_name, role, organization, assigned_departments, is_demo_account, password_hash, is_active, created_at FROM user_accounts
                """))
                conn.execute(text("DROP TABLE user_accounts"))
                conn.execute(text("ALTER TABLE user_accounts_new RENAME TO user_accounts"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_user_accounts_username ON user_accounts (username)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_user_accounts_staff_id ON user_accounts (staff_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_user_accounts_email ON user_accounts (email)"))
                conn.execute(text("PRAGMA foreign_keys=ON"))

        qe_row = conn.execute(
            text("SELECT sql FROM sqlite_master WHERE type='table' AND name='queue_entries'")
        ).fetchone()
        if qe_row and qe_row[0] and "'awaiting_triage'" not in qe_row[0]:
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            conn.execute(text("""
                CREATE TABLE queue_entries_new (
                    id INTEGER NOT NULL PRIMARY KEY,
                    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                    assessment_id INTEGER UNIQUE REFERENCES triage_assessments(id) ON DELETE CASCADE,
                    token_number VARCHAR(32) NOT NULL UNIQUE,
                    confirmed_priority INTEGER,
                    preliminary_priority INTEGER,
                    recommended_department VARCHAR(100) NOT NULL,
                    confirmed_department VARCHAR(100),
                    status VARCHAR(32) NOT NULL DEFAULT 'awaiting_review',
                    arrival_time DATETIME NOT NULL,
                    review_confirmed_at DATETIME,
                    consultation_started_at DATETIME,
                    completed_at DATETIME,
                    created_at DATETIME NOT NULL,
                    CONSTRAINT ck_queue_status CHECK (status IN ('awaiting_triage', 'awaiting_review', 'waiting', 'under_consultation', 'completed', 'referred_emergency'))
                )
            """))
            conn.execute(text("""
                INSERT INTO queue_entries_new
                SELECT id, patient_id, assessment_id, token_number, confirmed_priority, preliminary_priority,
                       recommended_department, confirmed_department, status, arrival_time, review_confirmed_at,
                       consultation_started_at, completed_at, created_at
                FROM queue_entries
            """))
            conn.execute(text("DROP TABLE queue_entries"))
            conn.execute(text("ALTER TABLE queue_entries_new RENAME TO queue_entries"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_queue_entries_patient_id ON queue_entries (patient_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_queue_entries_token_number ON queue_entries (token_number)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_queue_entries_status ON queue_entries (status)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_queue_entries_arrival_time ON queue_entries (arrival_time)"))
            conn.execute(text("PRAGMA foreign_keys=ON"))
