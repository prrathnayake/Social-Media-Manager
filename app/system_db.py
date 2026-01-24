"""
System Database
Global SQLite storage for user identity and cross-project usage tracking.
"""
import os
import sqlite3
from typing import Optional
from app.config import settings
from app.logger import get_logger

logger = get_logger()

# Global connection reuse pattern for system DB? 
# For CLI simplicity, we'll connect per-request or let usage guard handle it.
SYSTEM_DB_PATH = os.path.join(settings.data_dir, "system.sqlite3")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    password_hash BLOB,           -- New: PBKDF2 hash
    salt BLOB,                    -- New: Random salt
    tier TEXT DEFAULT 'free',
    credit_balance REAL DEFAULT 0.0,      -- New: Current credits
    total_credits_purchased REAL DEFAULT 0.0, -- New: Traceability
    last_renewal_date DATETIME,           -- New: For monthly reset
    plan_start_date DATETIME,             -- New: billing cycle start
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS global_usage_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    project_id TEXT,
    unit_type TEXT NOT NULL,
    cost REAL DEFAULT 1.0,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY, -- name
    owner_id TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""

def init_system_db():
    """Ensure system database exists with schema and migrate columns if needed."""
    os.makedirs(os.path.dirname(SYSTEM_DB_PATH), exist_ok=True)
    
    conn = sqlite3.connect(SYSTEM_DB_PATH)
    try:
        conn.executescript(SCHEMA)
        
        # Migration: Ensure new columns exist if table already existed without them
        cur = conn.execute("PRAGMA table_info(users)")
        columns = {row[1] for row in cur.fetchall()}
        
        # List of new columns to check and add
        new_cols = [
            ("password_hash", "BLOB"),
            ("salt", "BLOB"),
            ("credit_balance", "REAL DEFAULT 0.0"),
            ("total_credits_purchased", "REAL DEFAULT 0.0"),
            ("last_renewal_date", "DATETIME"),
            ("plan_start_date", "DATETIME")
        ]
        
        for col, dtype in new_cols:
            if col not in columns:
                try:
                    logger.info(f"Migrating system DB: Adding {col} to users")
                    conn.execute(f"ALTER TABLE users ADD COLUMN {col} {dtype}")
                except Exception as e:
                    logger.warning(f"Failed to add column {col}: {e}")

        # Ensure default user exists (with dummy hash/salt if needed? No, leave null for now)
        conn.execute("""
            INSERT OR IGNORE INTO users (id, username, tier, credit_balance)
            VALUES ('local_user', 'Local CLI User', 'free', 100.0)
        """)
        conn.commit()
    except Exception as e:
        logger.error(f"Failed to init system DB: {e}")
        raise
    finally:
        conn.close()

def get_system_conn() -> sqlite3.Connection:
    """Get a connection to the system database."""
    if not os.path.exists(SYSTEM_DB_PATH):
        init_system_db()
    
    return sqlite3.connect(SYSTEM_DB_PATH)
