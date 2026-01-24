"""
User Preferences Manager
Loads and saves user preferences from storage.
"""
import json
from typing import Dict, Any, Optional
from app.logger import get_logger
from app.db import get_project_db

logger = get_logger()

class PreferencesManager:
    def __init__(self, user_id: str):
        self.user_id = user_id

    def load_preferences(self) -> Dict[str, Any]:
        """Load preferences for the current user."""
        from app.context import get_project_dir
        project_dir = get_project_dir()
        if not project_dir: return {}
        
        conn = get_project_db(project_dir).connect()
        try:
            # Check table existence (robustness)
            try:
                cur = conn.execute("SELECT value FROM project_metadata WHERE key = ?", (f"prefs_{self.user_id}",))
                row = cur.fetchone()
                if row:
                    return json.loads(row[0])
            except Exception: 
                pass # Table or key might not exist
            return {}
        except Exception as e:
            logger.error(f"Failed to load preferences: {e}")
            return {}
        finally:
            conn.close()

    def save_preferences(self, prefs: Dict[str, Any]):
        """Save preferences."""
        from app.context import get_project_dir
        project_dir = get_project_dir()
        if not project_dir: return

        conn = get_project_db(project_dir).connect()
        try:
            conn.execute("""
                INSERT OR REPLACE INTO project_metadata (key, value, updated_at)
                VALUES (?, ?, datetime('now'))
            """, (f"prefs_{self.user_id}", json.dumps(prefs)))
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to save preferences: {e}")
        finally:
            conn.close()
