"""
Database module for per-project SQLite storage.
Each project has its own SQLite database for messages and summaries.
"""
import os
import sqlite3
from dataclasses import dataclass
from app.logger import get_logger

# Initialize logger
logger = get_logger()

# Database schema for messages and summaries
SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS summaries (
  conversation_id TEXT PRIMARY KEY,
  summary TEXT NOT NULL,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS organic_memories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  content TEXT NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS project_metadata (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chats (
  conversation_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  last_message_at DATETIME
);

CREATE TABLE IF NOT EXISTS usage_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  project_id TEXT,
  unit_type TEXT NOT NULL,
  cost REAL DEFAULT 1.0,
  timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""


@dataclass
class ProjectDB:
    """
    Represents a project-specific SQLite database.
    
    Attributes:
        path: File path to the SQLite database file
    """
    path: str

    def connect(self) -> sqlite3.Connection:
        """
        Create or connect to the project database.
        
        This function performs several critical operations:
        1. Creates the database directory if it doesn't exist
        2. Opens a connection to the SQLite database file
        3. Enables WAL (Write-Ahead Logging) mode for better concurrency
        4. Executes the schema SQL to create tables if they don't exist
        
        Returns:
            sqlite3.Connection: Active database connection ready for queries
        """
        # Ensure directory exists
        db_dir = os.path.dirname(self.path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        
        # Connect to database
        # check_same_thread=False is allowed if we manage concurrency correctly (connection per thread)
        conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        
        # Concurrency settings
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=30000;")
        
        # Initialize schema
        conn.executescript(SCHEMA)
        
        # Schema Version Management
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER)")
            cur = conn.execute("SELECT version FROM schema_version LIMIT 1")
            row = cur.fetchone()
            
            if row is None:
                conn.execute("INSERT INTO schema_version (version) VALUES (1)")
                conn.commit()
        except Exception:
            pass # Suppress version check errors
        
        return conn

from contextlib import contextmanager

@contextmanager
def db_conn(db_path: str):
    """
    Context manager for safe database connections.
    Ensures connection is closed after use.
    """
    db = ProjectDB(path=db_path)
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def get_project_db(project_dir: str) -> ProjectDB:
    """
    Factory function to create a ProjectDB instance for a project directory.
    
    This function constructs the database file path by joining the project
    directory with "project.sqlite3". It's a convenience function that
    standardizes how database paths are created across the application.
    
    The database file will be created in the project directory when connect()
    is called, ensuring all project data (DB + RAG index) stays together.
    
    Args:
        project_dir: Absolute or relative directory path for the project.
                     Example: "data/projects/myproject"
        
    Returns:
        ProjectDB: A ProjectDB instance configured for the project.
                   The path attribute will be set to <project_dir>/project.sqlite3
        
    Example:
        >>> db = get_project_db("data/projects/test")
        >>> # db.path is now "data/projects/test/project.sqlite3"
        >>> conn = db.connect()  # Creates DB file if needed
    """
    db_path = os.path.join(project_dir, "project.sqlite3")
    logger.debug(f"Getting project DB for: {project_dir} -> {db_path}")
    return ProjectDB(path=db_path)


def get_global_db(user_id: str) -> ProjectDB:
    """
    Factory function to create a ProjectDB instance for a user's global memory.
    
    This stores cross-project user preferences and stable facts.
    Location: data/users/<user_id>/global.sqlite3
    """
    # Assuming 'data' at root, parallel to 'app'
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    user_dir = os.path.join(root_dir, "data", "users", user_id)
    db_path = os.path.join(user_dir, "global.sqlite3")
    
    logger.debug(f"Getting global DB for user: {user_id} -> {db_path}")
    return ProjectDB(path=db_path)

