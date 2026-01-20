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


class ChatManager:
    """Manages chat metadata within a specific project."""
    
    def __init__(self, project_name: str = None):
        if project_name is None:
            project_name = DEFAULT_PROJECT_NAME
        
        self.project_name = project_name
        self.project_dir = ProjectManager.get_project_path(project_name)
        self.db = get_project_db(self.project_dir)

    def _get_conn(self):
        return self.db.connect()

    def create_chat(self, name: str) -> str:
        """Creates a new chat with a name. Returns conversation_id."""
        cid = str(uuid.uuid4())
        conn = self._get_conn()
        try:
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
        conn = self._get_conn()
        cur = conn.execute(
            "SELECT conversation_id, name, created_at FROM chats ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )
        return cur.fetchall()

    def get_chat(self, conversation_id: str) -> Optional[Tuple[str, str]]:
        """Returns (id, name) if found."""
        conn = self._get_conn()
        cur = conn.execute("SELECT conversation_id, name FROM chats WHERE conversation_id = ?", (conversation_id,))
        row = cur.fetchone()
        return row if row else None

    def rename_chat(self, conversation_id: str, new_name: str):
        conn = self._get_conn()
        conn.execute("UPDATE chats SET name = ? WHERE conversation_id = ?", (new_name, conversation_id))
        conn.commit()

    def delete_chat(self, conversation_id: str):
        """Deletes chat metadata AND messages/summaries."""
        conn = self._get_conn()
        # Cascading delete manually since we don't have FKs enforced strictly yet or tables might be loose
        conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        conn.execute("DELETE FROM summaries WHERE conversation_id = ?", (conversation_id,))
        conn.execute("DELETE FROM chats WHERE conversation_id = ?", (conversation_id,))
        conn.commit()
