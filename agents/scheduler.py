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
        self.data_dir = settings.data_dir
        self.schedule_file = os.path.join(self.data_dir, "schedule.json")
        self._ensure_file()
        self.schedule: List[Dict] = self._load_schedule()

    def _ensure_file(self):
        if not os.path.exists(self.data_dir):
            os.makedirs(self.data_dir, exist_ok=True)
        if not os.path.exists(self.schedule_file):
            self._save_schedule([])

    def _load_schedule(self) -> List[Dict]:
        try:
            with open(self.schedule_file, 'r') as f:
                return json.load(f)
        except Exception:
            return []

    def _save_schedule(self, schedule: List[Dict]):
        try:
            # atomic write (write to temp then rename) could be better but keeping simple for now
            with open(self.schedule_file, 'w') as f:
                json.dump(schedule, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Error saving schedule: {e}")

    def schedule_post(self, content: str, post_time: datetime.datetime) -> str:
        """
        Schedules a post for a specific time.
        """
        # 1. Validation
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
            # We accept it but mark as 'past'? Or reject? 
            # User goal: "Validate datetime... Reject invalid timestamps early"
            # Assuming "invalid" includes "in the past" for scheduling purposes, 
            # but sometimes you might want to backdate. Let's allowing "now" essentially.
            # For this agent, let's warn but allow (maybe they want to log a past post).
            # Actually, let's allow it but log it.
        
        # 2. Key/UUID generation
        post_id = str(uuid.uuid4())
        
        entry = {
            "id": post_id,
            "content": content,
            "time": post_time.isoformat(),
            "status": "pending",
            "created_at": datetime.datetime.now().isoformat()
        }
        
        # 3. Prevent overwriting: append safe
        self.schedule.append(entry)
        self._save_schedule(self.schedule)
        
        logger.info(f"Scheduled post {post_id} for {post_time}")
        return f"Post scheduled: ID={post_id} Time={post_time.strftime('%Y-%m-%d %H:%M')}"
