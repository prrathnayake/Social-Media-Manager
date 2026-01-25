import datetime
import json
import os
import uuid
from typing import List, Dict, Optional
from app.config import settings
from app.logger import get_logger

logger = get_logger()

class Scheduler:
    def __init__(self):
        self.default_dir = settings.data_dir
        self.default_file = os.path.join(self.default_dir, "schedule.json")

    def _get_file_path(self, project_dir: Optional[str] = None) -> str:
        if project_dir:
            from app.security import safe_join
            # Ensure folder exists
            sched_dir = project_dir
            if not os.path.exists(sched_dir):
                 os.makedirs(sched_dir, exist_ok=True)
            return safe_join(sched_dir, "schedule.json")
        
        # Fallback to global
        if not os.path.exists(self.default_dir):
            os.makedirs(self.default_dir, exist_ok=True)
        return self.default_file

    def _load_schedule(self, file_path: str) -> List[Dict]:
        if not os.path.exists(file_path):
            return []
        try:
            with open(file_path, 'r') as f:
                return json.load(f)
        except Exception:
            return []

    def _save_schedule(self, schedule: List[Dict], file_path: str):
        try:
            with open(file_path, 'w') as f:
                json.dump(schedule, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Error saving schedule to {file_path}: {e}")

    def schedule_post(self, content: str, post_time: datetime.datetime, project_dir: Optional[str] = None) -> str:
        """
        Schedules a post for a specific time.
        """
        # 1. Resolve path
        file_path = self._get_file_path(project_dir)

        # 2. Validation
        if not isinstance(post_time, datetime.datetime):
            try:
                # Attempt to parse if string, though type hint says datetime
                # In runtime from tool calls, it might come as string if not handled by tool definition
                if isinstance(post_time, str):
                    post_time = datetime.datetime.fromisoformat(post_time)
                else:
                        raise ValueError("Invalid time format")
            except ValueError:
                logger.warning(f"Scheduler rejected invalid time: {post_time}")
                return "Error: Invalid time format. Use ISO 8601."
        
        if post_time < datetime.datetime.now():
            logger.warning(f"Scheduler rejected past time: {post_time}")
            # We accept it but log it.
        
        # 3. Key/UUID generation
        post_id = str(uuid.uuid4())
        
        entry = {
            "id": post_id,
            "content": content,
            "time": post_time.isoformat(),
            "status": "pending",
            "created_at": datetime.datetime.now().isoformat()
        }
        
        # 4. Load, Append, Save
        schedule = self._load_schedule(file_path)
        schedule.append(entry)
        self._save_schedule(schedule, file_path)
        
        logger.info(f"Scheduled post {post_id} for {post_time} in {file_path}")
        return f"Post scheduled: ID={post_id} Time={post_time.strftime('%Y-%m-%d %H:%M')}"
