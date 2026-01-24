"""
Memory storage module for conversation messages and summaries.
Handles CRUD operations for messages and rolling summaries per conversation.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple, Optional
import sqlite3
from app.logger import get_logger
from app.security import crypto  # Import security module

# Initialize logger
logger = get_logger()


@dataclass
class MemoryStore:
    """
    Stores and retrieves conversation messages and summaries.
    Uses per-operation connections for thread safety.
    """
    db_path: str

    def _get_conn(self):
        """Helper to get safe connection context."""
        from app.db import db_conn
        return db_conn(self.db_path)

    def add_message(self, conversation_id: str, role: str, content: str) -> None:
        """
        Add a message to the conversation history in the database.
        """
        logger.debug(f"Adding message to conversation {conversation_id[:8]}... (role={role}, len={len(content)})")
        try:
            # ENCRYPT
            encrypted_content = crypto.encrypt(content)
            
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)",
                    (conversation_id, role, encrypted_content),
                )
                conn.commit()
            logger.debug(f"Message added successfully")
        except Exception as e:
            logger.error(f"Failed to add message: {e}", exc_info=True)
            raise

    def get_recent(self, conversation_id: str, limit: int) -> List[Tuple[str, str]]:
        """
        Retrieve the most recent messages from a conversation thread.
        """
        logger.debug(f"Getting recent {limit} messages for conversation {conversation_id[:8]}...")
        try:
            with self._get_conn() as conn:
                cur = conn.execute(
                    "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
                    (conversation_id, limit),
                )
                rows = cur.fetchall()
            
            # DECRYPT
            decrypted_rows = []
            for role, encrypted_content in rows:
                decrypted_rows.append((role, crypto.decrypt(encrypted_content)))
                
            result = list(reversed(decrypted_rows))  # Reverse to get chronological order
            logger.debug(f"Retrieved {len(result)} recent messages")
            return result
        except Exception as e:
            logger.error(f"Failed to get recent messages: {e}", exc_info=True)
            raise

    def get_full_text(self, conversation_id: str) -> str:
        """
        Retrieve the complete conversation history as a formatted string.
        """
        logger.debug(f"Getting full conversation text for {conversation_id[:8]}...")
        try:
            with self._get_conn() as conn:
                cur = conn.execute(
                    "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id ASC",
                    (conversation_id,),
                )
                rows = cur.fetchall()
            
            # DECRYPT
            decrypted_rows = [(r, crypto.decrypt(c)) for r, c in rows]
            
            result = "\n".join([f"{r}: {c}" for r, c in decrypted_rows])
            logger.debug(f"Retrieved full conversation ({len(result)} chars)")
            return result
        except Exception as e:
            logger.error(f"Failed to get full conversation text: {e}", exc_info=True)
            raise

    def get_summary(self, conversation_id: str) -> str:
        """
        Retrieve the rolling summary for a conversation thread.
        """
        logger.debug(f"Getting summary for conversation {conversation_id[:8]}...")
        try:
            with self._get_conn() as conn:
                cur = conn.execute(
                    "SELECT summary FROM summaries WHERE conversation_id=?",
                    (conversation_id,),
                )
                row = cur.fetchone()
            if row:
                # DECRYPT
                summary = crypto.decrypt(row[0])
                logger.debug(f"Found summary ({len(summary)} chars)")
                return summary
            else:
                logger.debug("No summary found")
                return ""
        except Exception as e:
            logger.error(f"Failed to get summary: {e}", exc_info=True)
            raise

    def set_summary(self, conversation_id: str, summary: str) -> None:
        """
        Store or update the rolling summary for a conversation thread.
        """
        logger.info(f"Setting summary for conversation {conversation_id[:8]}... ({len(summary)} chars)")
        try:
            # ENCRYPT
            encrypted_summary = crypto.encrypt(summary)
            
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO summaries(conversation_id, summary) VALUES(?, ?) "
                    "ON CONFLICT(conversation_id) DO UPDATE SET summary=excluded.summary, updated_at=CURRENT_TIMESTAMP",
                    (conversation_id, encrypted_summary),
                )
                conn.commit()
            logger.debug("Summary saved successfully")
        except Exception as e:
            logger.error(f"Failed to set summary: {e}", exc_info=True)
            raise

    def get_conversations(self, limit: int = 10) -> List[Tuple[str, str, str]]:
        """
        Get list of recent conversations (id, last_message_date, summary).
        """
        try:
            # Join messages to find last update, and summaries to get summary text
            query = """
                SELECT 
                    m.conversation_id, 
                    MAX(m.id) as last_msg_id,
                    COALESCE(s.summary, 'No summary') as summary
                FROM messages m
                LEFT JOIN summaries s ON m.conversation_id = s.conversation_id
                GROUP BY m.conversation_id
                ORDER BY last_msg_id DESC
                LIMIT ?
            """
            with self._get_conn() as conn:
                cur = conn.execute(query, (limit,))
                rows = cur.fetchall()
                
            # DECRYPT summary in preview
            results = []
            for row in rows:
                cid = row[0]
                summary = row[2]
                if summary != 'No summary':
                    summary = crypto.decrypt(summary)
                results.append((cid, "Recent", summary))
            return results
        except Exception as e:
            logger.error(f"Failed to list conversations: {e}")
            return []

    def __post_init__(self):
        """Ensure schema exists and is up to date."""
        self._ensure_schema()

    def _ensure_schema(self):
        """Create or migrate tables."""
        # Organic Memories
        with self._get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS organic_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT,
                    type TEXT DEFAULT 'fact',
                    source TEXT DEFAULT 'agent',
                    importance INTEGER DEFAULT 3,
                    expires_at TIMESTAMP,
                    is_active BOOLEAN DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Basic migration: check if columns exist, if not add them
            try:
                conn.execute("SELECT importance FROM organic_memories LIMIT 1")
            except:
                # Add missing columns
                for col_def in [
                    "type TEXT DEFAULT 'fact'",
                    "source TEXT DEFAULT 'agent'",
                    "is_active BOOLEAN DEFAULT 1",
                    "importance INTEGER DEFAULT 3",
                    "expires_at TIMESTAMP"
                ]:
                    try:
                        conn.execute(f"ALTER TABLE organic_memories ADD COLUMN {col_def}")
                    except: pass
    
    def get_all_memories(self) -> List[str]:
        """Fetch all ACTIVE organic memories for rebuilding index."""
        try:
            with self._get_conn() as conn:
                cur = conn.execute(
                    "SELECT content FROM organic_memories WHERE is_active=1 ORDER BY created_at DESC"
                )
                rows = cur.fetchall()
            # DECRYPT
            return [crypto.decrypt(row[0]) for row in rows]
        except Exception:
            return []

    def list_active_memories(self, limit: int = 50) -> List[Tuple[int, str, str, str]]:
        """List active memories for CLI viewing. Returns (id, content, type, source)"""
        try:
            with self._get_conn() as conn:
                cur = conn.execute(
                    "SELECT id, content, type, source FROM organic_memories WHERE is_active=1 ORDER BY created_at DESC LIMIT ?",
                    (limit,)
                )
                rows = cur.fetchall()
            # DECRYPT content
            results = []
            for row in rows:
                results.append((row[0], crypto.decrypt(row[1]), row[2], row[3]))
            return results
        except Exception:
            return []

    def get_user_pinned_memories(self) -> List[str]:
        """Get memories explicitly added by user."""
        try:
            with self._get_conn() as conn:
                cur = conn.execute(
                    "SELECT content FROM organic_memories WHERE is_active=1 AND source='user' ORDER BY created_at DESC"
                )
                rows = cur.fetchall()
            # DECRYPT
            return [crypto.decrypt(row[0]) for row in rows]
        except Exception:
            return []

    def add_organic_memory(
        self, 
        content: str, 
        source: str = "agent", 
        mem_type: str = "fact",
        importance: int = 3,
        expires_at: Optional[str] = None
    ) -> None:
        """
        Add a persistent organic memory.
        """
        try:
            # ENCRYPT
            encrypted_content = crypto.encrypt(content)
            
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO organic_memories (content, source, type, importance, expires_at) VALUES (?, ?, ?, ?, ?)",
                    (encrypted_content, source, mem_type, importance, expires_at)
                )
                conn.commit()
            logger.info(f"Added organic memory (source={source}, type={mem_type}, rating={importance})")
        except Exception as e:
            logger.error(f"Failed to add organic memory: {e}")

    def delete_organic_memory(self, content: str) -> bool:
        """
        Soft-delete an organic memory by content (agent tool usage).
        """
        try:
            target_id = None
            with self._get_conn() as conn:
                cur = conn.execute("SELECT id, content FROM organic_memories WHERE is_active=1")
                rows = cur.fetchall()
                
            for row in rows:
                decrypted = crypto.decrypt(row[1])
                if decrypted == content:
                    target_id = row[0]
                    break
            
            if target_id:
                return self.delete_memory_by_id(target_id)
            return False

        except Exception as e:
            logger.error(f"Failed to delete organic memory: {e}")
            return False

    def delete_memory_by_id(self, mem_id: int) -> bool:
        """Soft-delete memory by ID (CLI usage)."""
        try:
            with self._get_conn() as conn:
                cur = conn.execute(
                    "UPDATE organic_memories SET is_active=0 WHERE id = ?",
                    (mem_id,)
                )
                conn.commit()
                return cur.rowcount > 0
        except Exception as e:
            logger.error(f"Failed to delete memory by ID: {e}")
            return False

    def clear_all_memories(self) -> bool:
        """Soft-delete ALL memories."""
        try:
            with self._get_conn() as conn:
                conn.execute("UPDATE organic_memories SET is_active=0")
                conn.commit()
            return True
        except Exception as e:
            logger.error(f"Failed to clear memories: {e}")
            return False

    def get_metadata(self, key: str) -> Optional[str]:
        """Get project metadata value."""
        try:
            with self._get_conn() as conn:
                cur = conn.execute("SELECT value FROM project_metadata WHERE key=?", (key,))
                row = cur.fetchone()
            return row[0] if row else None
        except Exception:
            return None

    def set_metadata(self, key: str, value: str) -> None:
        """Set project metadata value."""
        try:
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO project_metadata (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
                    (key, value)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Failed to set metadata: {e}")
