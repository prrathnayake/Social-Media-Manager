import os
import uuid
import sqlite3
from typing import List, Optional, Tuple
from app.config import settings
from app.db import get_project_db
from app.logger import get_logger

logger = get_logger()

DEFAULT_PROJECT_NAME = "_default"

class ProjectManager:
    """Manages project directories and listing."""
    
    @staticmethod
    def ensure_default_project():
        """Creates the _default project directory if it doesn't exist."""
        path = os.path.join(settings.data_dir, DEFAULT_PROJECT_NAME)
        os.makedirs(path, exist_ok=True)
        return path

    @staticmethod
    def list_projects() -> List[str]:
        """Lists all project names in the data directory."""
        if not os.path.exists(settings.data_dir):
            return []
        
        projects = []
        for d in os.listdir(settings.data_dir):
            full_path = os.path.join(settings.data_dir, d)
            if os.path.isdir(full_path):
                projects.append(d)
        return sorted(projects)

    @staticmethod
    def get_project_path(name: str) -> str:
        if name is None:
            name = DEFAULT_PROJECT_NAME
        return os.path.join(settings.data_dir, name)

    @staticmethod
    def create_project(name: str, owner_id: str) -> str:
        """
        Creates a new project directory and registers ownership.
        Returns the project path.
        """
        path = ProjectManager.get_project_path(name)
        
        # 1. Create Directory
        if not os.path.exists(path):
            os.makedirs(path, exist_ok=True)
            logger.info(f"Created project directory: {name}")
            
        # 2. Register Ownership in SystemDB
        from app.system_db import get_system_conn
        conn = get_system_conn()
        try:
            conn.execute(
                "INSERT OR IGNORE INTO projects (id, owner_id) VALUES (?, ?)",
                (name, owner_id)
            )
            conn.commit()
            logger.info(f"Registered project '{name}' to owner '{owner_id}'")
        except Exception as e:
            logger.error(f"Failed to register project ownership: {e}")
        finally:
            conn.close()
            
        return path

    @staticmethod
    def check_access(name: str, user_id: str) -> bool:
        """
        Verifies if the user is allowed to access the project.
        Auto-claims legacy projects if they exist on disk but not in DB.
        """
        from app.system_db import get_system_conn
        
        # Default project is always accessible (or owned by system?)
        if name == DEFAULT_PROJECT_NAME:
            return True
            
        conn = get_system_conn()
        try:
            cur = conn.execute("SELECT owner_id FROM projects WHERE id = ?", (name,))
            row = cur.fetchone()
            
            if row:
                # Project exists in DB -> Strict Check
                owner = row[0]
                return owner == user_id
            else:
                # Project NOT in DB -> Check Disk
                path = ProjectManager.get_project_path(name)
                if os.path.exists(path) and os.path.isdir(path):
                    # Legacy project: Auto-claim
                    logger.warning(f"Auto-claiming legacy project '{name}' for user '{user_id}'")
                    conn.execute("INSERT INTO projects (id, owner_id) VALUES (?, ?)", (name, user_id))
                    conn.commit()
                    return True
                else:
                    # Project doesn't exist anywhere
                    return False # Or True if we allow non-existent to mean "creation allowed"? 
                    # Usually check_access is for switching. Creation is separate.
        except Exception as e:
            logger.error(f"Access check failed: {e}")
            return False
        finally:
            conn.close()


class ChatManager:
    """Manages chat metadata within a specific project."""
    
    def __init__(self, project_name: str = None):
        if project_name is None:
            project_name = DEFAULT_PROJECT_NAME
        
        self.project_name = project_name
        self.project_dir = ProjectManager.get_project_path(project_name)
        # Store path for connection factory
        self.db_path = os.path.join(self.project_dir, "project.sqlite3")

    def _get_conn(self):
        """Helper to get safe connection."""
        from app.db import db_conn
        return db_conn(self.db_path)

    def create_chat(self, name: str) -> str:
        """Creates a new chat with a name. Returns conversation_id."""
        import re
        # Fix for "U n t i t l e d" bug: Collapse multiple spaces and strip
        name = re.sub(r'\s+', ' ', name).strip()
        
        # Aggressive Wide Text Fix: "U n t i t l e d" -> "Untitled"
        # If the string has many single spaces between chars. 
        # Check if > 40% of chars are spaces?
        if len(name) > 5 and name.count(' ') > (len(name) / 2.5):
             # It's likely wide text. 
             # Safety: Only collapse if it results in valid words? 
             # Simple heuristic: Just remove all spaces? No, "New Chat" -> "NewChat".
             # Specific fix for "Untitled" variants
             if "u n t i t l e" in name.lower():
                 name = name.replace(" ", "")
                 
        cid = str(uuid.uuid4())
        try:
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO chats (conversation_id, name) VALUES (?, ?)",
                    (cid, name)
                )
                conn.commit()
            logger.info(f"Created chat '{name}' ({cid}) in project '{self.project_name}'")
            return cid
        except Exception as e:
            logger.error(f"Failed to create chat: {e}")
            raise

    def list_chats(self, limit: int = 20) -> List[Tuple[str, str, str]]:
        """Returns list of (id, name, created_at) ordered by newest."""
        with self._get_conn() as conn:
            cur = conn.execute(
                "SELECT conversation_id, name, created_at FROM chats ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
            return cur.fetchall()

    def get_chat(self, conversation_id: str) -> Optional[Tuple[str, str]]:
        """Returns (id, name) if found."""
        with self._get_conn() as conn:
            cur = conn.execute("SELECT conversation_id, name FROM chats WHERE conversation_id = ?", (conversation_id,))
            row = cur.fetchone()
        return row if row else None

    def rename_chat(self, conversation_id: str, new_name: str):
        with self._get_conn() as conn:
            conn.execute("UPDATE chats SET name = ? WHERE conversation_id = ?", (new_name, conversation_id))
            conn.commit()

    def delete_chat(self, conversation_id: str):
        """Deletes chat metadata AND messages/summaries."""
        with self._get_conn() as conn:
            # Cascading delete manually since we don't have FKs enforced strictly yet or tables might be loose
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
            conn.execute("DELETE FROM summaries WHERE conversation_id = ?", (conversation_id,))
            conn.execute("DELETE FROM chats WHERE conversation_id = ?", (conversation_id,))
            conn.commit()
