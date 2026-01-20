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
        
        WAL mode allows multiple readers and one writer simultaneously,
        which is important for concurrent access patterns. The schema
        creates two tables: 'messages' for chat history and 'summaries'
        for conversation summaries.
        
        The database file is created at self.path, which is typically
        <project_dir>/project.sqlite3.
        
        Returns:
            sqlite3.Connection: Active database connection ready for queries
            
        Raises:
            OSError: If directory creation fails
            sqlite3.Error: If database connection or schema execution fails
            
        Example:
            >>> db = ProjectDB(path="data/projects/myproj/project.sqlite3")
            >>> conn = db.connect()
            >>> cursor = conn.execute("SELECT COUNT(*) FROM messages")
        """
        logger.debug(f"Connecting to project database: {self.path}")
        
        # Ensure directory exists
        db_dir = os.path.dirname(self.path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
            logger.debug(f"Created database directory: {db_dir}")
        
        # Connect to database
        # check_same_thread=False is required because the MemoryStore connection 
        # is shared across parallel threads (ThreadPoolExecutor) in app/graph.py
        conn = sqlite3.connect(self.path, check_same_thread=False)
        logger.debug(f"Connected to database: {self.path}")
        
        # Enable WAL (Write-Ahead Logging) mode for better concurrency
        conn.execute("PRAGMA journal_mode=WAL;")
        logger.debug("Enabled WAL mode for database")
        
        # Initialize schema
        logger.debug(f"[ProjectDB] Executing SCHEMA (len={len(SCHEMA)})")
        conn.executescript(SCHEMA)
        
        # Check and update schema version
        try:
            # Create version table if not exists
            conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER)")
            
            # Check current version
            cur = conn.execute("SELECT version FROM schema_version LIMIT 1")
            row = cur.fetchone()
            
            if row is None:
                # Initialize version 1
                conn.execute("INSERT INTO schema_version (version) VALUES (1)")
                conn.commit()
                logger.debug("Initialized schema version 1")
            else:
                logger.debug(f"Database schema version: {row[0]}")
        except Exception as e:
            logger.error(f"Error checking/updating schema version: {e}")
            # Non-fatal for now, but good to log
            
        logger.debug("Database schema initialized")
        
        return conn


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

