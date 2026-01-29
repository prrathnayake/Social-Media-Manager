"""
Memory storage module for conversation messages and summaries.
Handles CRUD operations for messages and rolling summaries per conversation.
"""
from __future__ import annotations
from typing import List, Tuple, Optional, Union
import sqlite3
from app.logger import get_logger

# Initialize logger
logger = get_logger()


class MemoryStore:
    """
    Stores and retrieves conversation messages and summaries.
    
    Attributes:
        conn: SQLite database connection
    """
    
    def __init__(self, conn_or_path: Union[sqlite3.Connection, str]):
        """
        Initialize MemoryStore with either a connection or database path.
        
        Args:
            conn_or_path: Either a sqlite3.Connection or a path to a database file.
        """
        if isinstance(conn_or_path, str):
            # Create connection from path
            self.conn = sqlite3.connect(conn_or_path, check_same_thread=False)
            self._ensure_schema()
        else:
            self.conn = conn_or_path
            self._ensure_schema()

    def add_message(self, conversation_id: str, role: str, content: str) -> None:
        """
        Add a message to the conversation history in the database.
        
        This function inserts a new message record into the 'messages' table.
        Each message is associated with a conversation_id (UUID), has a role
        (either 'user' or 'assistant'), and contains the message text. The
        database automatically adds a timestamp via DEFAULT CURRENT_TIMESTAMP.
        
        The function uses parameterized queries (? placeholders) to prevent
        SQL injection attacks. After insertion, it commits the transaction
        to ensure the message is persisted.
        
        Args:
            conversation_id: Unique identifier (typically UUID string) for the
                           conversation thread. All messages in a conversation
                           share the same conversation_id.
            role: Message role, must be 'user' or 'assistant'. The 'user' role
                 represents human input, 'assistant' represents AI responses.
            content: The actual message text content. Can be any length, stored
                    as TEXT in SQLite.
        
        Returns:
            None: This function modifies the database but returns nothing.
        
        Raises:
            sqlite3.Error: If the database operation fails (connection lost,
                          constraint violation, etc.)
        
        Side Effects:
            - Inserts a row into the 'messages' table
            - Commits the transaction
            - Logs the operation for debugging
        
        Example:
            >>> store.add_message("abc-123", "user", "Hello, how are you?")
            >>> store.add_message("abc-123", "assistant", "I'm doing well!")
        """
        logger.debug(f"Adding message to conversation {conversation_id[:8]}... (role={role}, len={len(content)})")
        try:
            self.conn.execute(
                "INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)",
                (conversation_id, role, content),
            )
            self.conn.commit()
            logger.debug(f"Message added successfully")
        except Exception as e:
            logger.error(f"Failed to add message: {e}", exc_info=True)
            raise

    def get_recent(self, conversation_id: str, limit: int) -> List[Tuple[str, str]]:
        """
        Retrieve the most recent messages from a conversation thread.
        
        This function fetches the last N messages (where N = limit) from a
        conversation, ordered by insertion time. It queries messages in descending
        order (newest first) then reverses them to return chronological order
        (oldest first), which is the natural order for conversation context.
        
        The function is used to build context for the LLM by including recent
        conversation history. This prevents the need to send the entire conversation
        history every time, reducing token usage and improving performance.
        
        Args:
            conversation_id: The UUID string identifying the conversation thread.
                           Only messages with this ID will be retrieved.
            limit: Maximum number of messages to return. Typical values are 10-20.
                  If the conversation has fewer messages than limit, all messages
                  are returned. If limit is 0, returns empty list.
        
        Returns:
            List[Tuple[str, str]]: List of (role, content) tuples in chronological
                                  order. Each tuple contains:
                                  - role: 'user' or 'assistant'
                                  - content: The message text
                                  Example: [('user', 'Hello'), ('assistant', 'Hi!')]
        
        Raises:
            sqlite3.Error: If database query fails
        
        Example:
            >>> messages = store.get_recent("abc-123", limit=5)
            >>> # Returns last 5 messages, oldest first
            >>> for role, content in messages:
            ...     print(f"{role}: {content}")
        """
        logger.debug(f"Getting recent {limit} messages for conversation {conversation_id[:8]}...")
        try:
            cur = self.conn.execute(
                "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
                (conversation_id, limit),
            )
            rows = cur.fetchall()
            result = list(reversed(rows))  # Reverse to get chronological order
            logger.debug(f"Retrieved {len(result)} recent messages")
            return result
        except Exception as e:
            logger.error(f"Failed to get recent messages: {e}", exc_info=True)
            raise

    def get_full_text(self, conversation_id: str) -> str:
        """
        Retrieve the complete conversation history as a formatted string.
        
        This function fetches ALL messages from a conversation (no limit) and
        formats them as a single string. Each message is formatted as "role: content"
        on a single line. Messages are ordered chronologically (oldest first).
        
        This is primarily used for generating conversation summaries when the
        conversation becomes too long. The full text is sent to the LLM to create
        a condensed summary that preserves important information.
        
        Warning: For very long conversations, this can return a very large string.
        The summary generation process uses this, so it's acceptable, but be
        mindful of memory usage for extremely long conversations.
        
        Args:
            conversation_id: The UUID string identifying the conversation thread.
                           All messages with this ID will be retrieved.
        
        Returns:
            str: A formatted string containing all messages, one per line.
                 Format: "role: content\nrole: content\n..."
                 Example: "user: Hello\nassistant: Hi there!\nuser: How are you?"
                 Returns empty string if conversation has no messages.
        
        Raises:
            sqlite3.Error: If database query fails
        
        Example:
            >>> full_text = store.get_full_text("abc-123")
            >>> # Returns: "user: Hello\nassistant: Hi!\nuser: How are you?"
            >>> len(full_text)  # Used to check if summary is needed
            45
        """
        logger.debug(f"Getting full conversation text for {conversation_id[:8]}...")
        try:
            cur = self.conn.execute(
                "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id ASC",
                (conversation_id,),
            )
            rows = cur.fetchall()
            result = "\n".join([f"{r}: {c}" for r, c in rows])
            logger.debug(f"Retrieved full conversation ({len(result)} chars)")
            return result
        except Exception as e:
            logger.error(f"Failed to get full conversation text: {e}", exc_info=True)
            raise

    def get_summary(self, conversation_id: str) -> str:
        """
        Retrieve the rolling summary for a conversation thread.
        
        A rolling summary is a condensed version of a conversation that preserves
        important information like user preferences, project goals, decisions made,
        and open questions. Summaries are generated automatically when conversations
        exceed a character threshold (see summary_trigger_chars in config).
        
        The summary is stored separately from messages and is updated (not appended)
        each time a new summary is generated. This allows the system to maintain
        context without including the entire conversation history in every LLM call.
        
        Args:
            conversation_id: The UUID string identifying the conversation thread.
                           Each conversation can have at most one summary.
        
        Returns:
            str: The summary text if one exists, otherwise an empty string ("").
                 The summary is typically a bullet-point list or short paragraph
                 generated by the LLM summarizing the conversation.
        
        Raises:
            sqlite3.Error: If database query fails
        
        Example:
            >>> summary = store.get_summary("abc-123")
            >>> if summary:
            ...     print("Using existing summary")
            ... else:
            ...     print("No summary yet, using full history")
        """
        logger.debug(f"Getting summary for conversation {conversation_id[:8]}...")
        try:
            cur = self.conn.execute(
                "SELECT summary FROM summaries WHERE conversation_id=?",
                (conversation_id,),
            )
            row = cur.fetchone()
            if row:
                logger.debug(f"Found summary ({len(row[0])} chars)")
                return row[0]
            else:
                logger.debug("No summary found")
                return ""
        except Exception as e:
            logger.error(f"Failed to get summary: {e}", exc_info=True)
            raise

    def set_summary(self, conversation_id: str, summary: str) -> None:
        """
        Store or update the rolling summary for a conversation thread.
        
        This function uses SQLite's INSERT ... ON CONFLICT syntax to handle both
        initial creation and updates in a single operation. If a summary already
        exists for the conversation_id, it's replaced with the new summary and the
        updated_at timestamp is refreshed. If no summary exists, a new row is inserted.
        
        The summary is typically generated by the LLM when a conversation exceeds
        the character threshold. This allows the system to maintain context without
        sending the entire conversation history in every request.
        
        Args:
            conversation_id: The UUID string identifying the conversation thread.
                           This serves as the primary key in the summaries table.
            summary: The summary text to store. This is typically generated by the
                   LLM and contains bullet points or short paragraphs summarizing
                   key information from the conversation. Can be any length.
        
        Returns:
            None: This function modifies the database but returns nothing.
        
        Raises:
            sqlite3.Error: If database operation fails (connection lost, etc.)
        
        Side Effects:
            - Inserts or updates a row in the 'summaries' table
            - Updates the updated_at timestamp to CURRENT_TIMESTAMP
            - Commits the transaction
            - Logs the operation
        
        Example:
            >>> summary = "- User prefers Python over JavaScript\n- Project goal: Build CLI tool"
            >>> store.set_summary("abc-123", summary)
            >>> # Summary is now stored and will be retrieved by get_summary()
        """
        logger.info(f"Setting summary for conversation {conversation_id[:8]}... ({len(summary)} chars)")
        try:
            self.conn.execute(
                "INSERT INTO summaries(conversation_id, summary) VALUES(?, ?) "
                "ON CONFLICT(conversation_id) DO UPDATE SET summary=excluded.summary, updated_at=CURRENT_TIMESTAMP",
                (conversation_id, summary),
            )
            self.conn.commit()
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
            cur = self.conn.execute(query, (limit,))
            return [(row[0], "Recent", row[2]) for row in cur.fetchall()]
        except Exception as e:
            logger.error(f"Failed to list conversations: {e}")
            return []

    def _ensure_schema(self):
        """Create or migrate tables."""
        # Messages table
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Summaries table
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS summaries (
                conversation_id TEXT PRIMARY KEY,
                summary TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Organic Memories
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS organic_memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT,
                type TEXT DEFAULT 'fact',
                source TEXT DEFAULT 'agent',
                scope TEXT DEFAULT 'project',
                is_active BOOLEAN DEFAULT 1,
                archived_at TIMESTAMP,
                archived_reason TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Basic migration: check if columns exist, if not add them
        try:
            self.conn.execute("SELECT type FROM organic_memories LIMIT 1")
        except:
            # Add missing columns
            self.conn.execute("ALTER TABLE organic_memories ADD COLUMN type TEXT DEFAULT 'fact'")
            self.conn.execute("ALTER TABLE organic_memories ADD COLUMN source TEXT DEFAULT 'agent'")
            self.conn.execute("ALTER TABLE organic_memories ADD COLUMN is_active BOOLEAN DEFAULT 1")
            self.conn.execute("ALTER TABLE organic_memories ADD COLUMN archived_at TIMESTAMP")
            self.conn.execute("ALTER TABLE organic_memories ADD COLUMN archived_reason TEXT")
            
        try:
            self.conn.execute("SELECT scope FROM organic_memories LIMIT 1")
        except:
             self.conn.execute("ALTER TABLE organic_memories ADD COLUMN scope TEXT DEFAULT 'project'")
        
        # Asset Log table
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS asset_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata TEXT,
                status TEXT DEFAULT 'pending',
                hash TEXT,
                parent_asset_id INTEGER,
                source TEXT DEFAULT 'generated',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(parent_asset_id) REFERENCES asset_log(id)
            )
        """)
        # --- INDEXES FOR ASSET LOG (Performance + Integrity) ---
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_asset_status_type ON asset_log(status, type, created_at)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_asset_hash ON asset_log(hash)")
        
        # Project Metadata table for key-value storage (knowledge fingerprints, etc.)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS project_metadata (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.conn.commit()
    
    def get_all_memories(self) -> List[str]:
        """Fetch all ACTIVE organic memories for rebuilding index."""
        try:
            cur = self.conn.execute(
                "SELECT content FROM organic_memories WHERE is_active=1 ORDER BY created_at DESC"
            )
            return [row[0] for row in cur.fetchall()]
        except Exception:
            return []

    def list_active_memories(self, limit: int = 50) -> List[Tuple[int, str, str, str]]:
        """List active memories for CLI viewing. Returns (id, content, type, source)"""
        try:
            cur = self.conn.execute(
                "SELECT id, content, type, source FROM organic_memories WHERE is_active=1 ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
            return cur.fetchall()
        except Exception:
            return []

    def get_user_pinned_memories(self) -> List[str]:
        """Get memories explicitly added by user."""
        try:
            cur = self.conn.execute(
                "SELECT content FROM organic_memories WHERE is_active=1 AND source='user' ORDER BY created_at DESC"
            )
            return [row[0] for row in cur.fetchall()]
        except Exception:
            return []

    def add_organic_memory(self, content: str, source: str = "agent", mem_type: str = "fact", importance: str = None, scope: str = "project") -> None:
        """
        Add a persistent organic memory.
        
        Args:
            content: The memory text
            source: Source of memory ('user' or 'agent')
            mem_type: Type classification ('fact', 'preference', 'brand_rule', 'decision')
            importance: Optional importance level (for compatibility, currently unused)
            scope: Scope of memory ('project' or 'global')
        """
        try:
            self.conn.execute(
                "INSERT INTO organic_memories (content, source, type, scope) VALUES (?, ?, ?, ?)",
                (content, source, mem_type, scope)
            )
            self.conn.commit()
            logger.info(f"Added organic memory (source={source}, type={mem_type}, scope={scope})")
        except Exception as e:
            logger.error(f"Failed to add organic memory: {e}")

    def delete_organic_memory(self, content: str) -> bool:
        """
        Soft-delete an organic memory by content (agent tool usage).
        """
        try:
            cur = self.conn.execute(
                "UPDATE organic_memories SET is_active=0 WHERE content = ?",
                (content,)
            )
            self.conn.commit()
            return cur.rowcount > 0
        except Exception as e:
            logger.error(f"Failed to delete organic memory: {e}")
            return False

    def delete_memory_by_id(self, mem_id: int) -> bool:
        """Soft-delete memory by ID (CLI usage)."""
        try:
            cur = self.conn.execute(
                "UPDATE organic_memories SET is_active=0 WHERE id = ?",
                (mem_id,)
            )
            self.conn.commit()
            return cur.rowcount > 0
        except Exception as e:
            logger.error(f"Failed to delete memory by ID: {e}")
            return False

    def clear_all_memories(self) -> bool:
        """Soft-delete ALL memories."""
        try:
            self.conn.execute("UPDATE organic_memories SET is_active=0, archived_at=CURRENT_TIMESTAMP, archived_reason='Manual Clear'")
            self.conn.commit()
            return True
        except Exception as e:
            logger.error(f"Failed to clear memories: {e}")
            return False

    def archive_memory(self, mem_id: int, reason: str) -> bool:
        """Soft-delete a memory with a reason."""
        try:
            self.conn.execute(
                "UPDATE organic_memories SET is_active=0, archived_at=CURRENT_TIMESTAMP, archived_reason=? WHERE id=?",
                (reason, mem_id)
            )
            self.conn.commit()
            return True
        except Exception as e:
            logger.error(f"Failed to archive memory {mem_id}: {e}")
            return False

    # --- ASSET LOG METHODS ---

    def log_asset(self, asset_type: str, content: str, metadata: str = "{}", 
                 status: str = "pending", asset_hash: str = None, 
                 parent_id: int = None, source: str = "generated") -> int:
        """Log a new asset production artifact."""
        try:
            cur = self.conn.execute(
                """INSERT INTO asset_log (type, content, metadata, status, hash, parent_asset_id, source) 
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (asset_type, content, metadata, status, asset_hash, parent_id, source)
            )
            self.conn.commit()
            return cur.lastrowid
        except Exception as e:
            logger.error(f"Failed to log asset: {e}")
            return -1

    def get_assets_by_type(self, asset_type: str, limit: int = 10, only_approved: bool = True) -> List[Tuple]:
        """Retrieve recent assets of a specific type."""
        try:
            query = "SELECT id, content, metadata, status FROM asset_log WHERE type = ?"
            params = [asset_type]
            
            if only_approved:
                query += " AND status = 'approved'"
                
            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)
            
            cur = self.conn.execute(query, tuple(params))
            return cur.fetchall()
        except Exception as e:
            logger.error(f"Failed to get assets: {e}")
            return []

    def update_asset_status(self, asset_id: int, status: str) -> bool:
        """Update the approval status of an asset."""
        try:
            cur = self.conn.execute(
                "UPDATE asset_log SET status = ? WHERE id = ?",
                (status, asset_id)
            )
            self.conn.commit()
            return cur.rowcount > 0
        except Exception as e:
            logger.error(f"Failed to update asset status: {e}")
            return False

    def get_metadata(self, key: str) -> Optional[str]:
        """Get project metadata value."""
        try:
            cur = self.conn.execute("SELECT value FROM project_metadata WHERE key=?", (key,))
            row = cur.fetchone()
            return row[0] if row else None
        except Exception:
            return None

    def set_metadata(self, key: str, value: str) -> None:
        """Set project metadata value."""
        try:
            self.conn.execute(
                "INSERT INTO project_metadata (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
                (key, value)
            )
            self.conn.commit()
        except Exception as e:
            logger.error(f"Failed to set metadata: {e}")
