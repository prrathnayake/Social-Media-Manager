"""
Core Memory Store
Manages conversation history (short-term memory) and persistence.
"""
import os
import json
import sqlite3
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from app.logger import get_logger
from app.db import get_project_db
from app.context import get_project_dir

logger = get_logger()

class MemoryStore:
    def __init__(self):
        pass

    def _get_db(self):
        project_dir = get_project_dir()
        if not project_dir:
            # Fallback or error if no project active
            # For simplicity, might fallback to a default or raise
            return None
        return get_project_db(project_dir)

    def add_message(self, conversation_id: str, role: str, content: str):
        """Add a message to the conversation history."""
        db = self._get_db()
        if not db: return
        
        try:
            conn = db.connect()
            conn.execute("""
                INSERT INTO messages (conversation_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
            """, (conversation_id, role, content, datetime.now().isoformat()))
            conn.commit()
            conn.close() # Important to close if not using context manager from db.py
        except Exception as e:
            logger.error(f"Failed to add message: {e}")
            
    def get_recent(self, conversation_id: str, limit: int = 10) -> List[Tuple[str, str]]:
        """Get recent messages as (role, content) tuples."""
        db = self._get_db()
        if not db: return []
        
        try:
            conn = db.connect()
            cur = conn.execute("""
                SELECT role, content FROM messages 
                WHERE conversation_id = ? 
                ORDER BY created_at DESC 
                LIMIT ?
            """, (conversation_id, limit))
            rows = cur.fetchall()
            conn.close()
            return list(reversed(rows))
        except Exception as e:
            logger.error(f"Failed to get recent messages: {e}")
            return []

    def get_summary(self, conversation_id: str) -> str:
        """Retrieve conversation summary."""
        db = self._get_db()
        if not db: return ""
        
        try:
            conn = db.connect()
            cur = conn.execute("SELECT summary FROM summaries WHERE conversation_id = ?", (conversation_id,))
            row = cur.fetchone()
            conn.close()
            return row[0] if row and row[0] else ""
        except Exception as e:
            logger.error(f"Failed to get summary: {e}")
            return ""

    def set_summary(self, conversation_id: str, summary: str):
        """Update conversation summary."""
        db = self._get_db()
        if not db: return
        
        try:
            conn = db.connect()
            conn.execute("""
                INSERT OR REPLACE INTO summaries (conversation_id, summary, updated_at)
                VALUES (?, ?, ?)
            """, (conversation_id, summary, datetime.now().isoformat()))
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Failed to set summary: {e}")

    def get_user_pinned_memories(self) -> List[str]:
        """Get pinned memories."""
        # Using organic_memories table as placeholder for pinned items for now
        db = self._get_db()
        if not db: return []
        
        try:
            conn = db.connect()
            # Fetch last 5 "organic" items as pinned/relevant
            cur = conn.execute("SELECT content FROM organic_memories ORDER BY created_at DESC LIMIT 5")
            rows = cur.fetchall()
            conn.close()
            return [r[0] for r in rows]
        except Exception as e:
            logger.error(f"Failed to get pinned memories: {e}")
            return []

    def get_full_text(self, conversation_id: str) -> str:
        """Get full conversation text."""
        db = self._get_db()
        if not db: return ""
        
        try:
            conn = db.connect()
            cur = conn.execute("SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY created_at ASC", (conversation_id,))
            rows = cur.fetchall()
            conn.close()
            return "\n".join([f"{r[0].upper()}: {r[1]}" for r in rows])
        except Exception as e:
            logger.error(f"Failed to get full text: {e}")
            return ""
