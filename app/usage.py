import os
import sqlite3
from enum import Enum, auto
from typing import Dict, Optional, Tuple
from dataclasses import dataclass
from app.db import get_project_db
from app.logger import get_logger
from app.repositories import DEFAULT_PROJECT_NAME

logger = get_logger()

class UnitType(Enum):
    CHAT_TURN = "chat_turn"
    COMPONENT_GEN = "component_gen"
    RESEARCH_RUN = "research_run"
    IMAGE_JOB = "image_job"
    UTILITY_CALL = "utility_call"
    # File operation types
    FILE_OP = "file_op"
    PDF_EXTRACT = "pdf_extract"
    IMAGE_CONVERT = "image_convert"

class UserTier(Enum):
    FREE = "free"
    PRO = "pro"
    TEAM = "team"

@dataclass
class UsageLimits:
    chat_turn: int
    component_gen: int
    research_run: int
    image_job: int

TIER_CONFIGS = {
    UserTier.FREE: UsageLimits(chat_turn=20, component_gen=30, research_run=6, image_job=5), # Enough for 1 image (cost 5)
    UserTier.PRO: UsageLimits(chat_turn=300, component_gen=500, research_run=100, image_job=100),
    UserTier.TEAM: UsageLimits(chat_turn=1000, component_gen=2000, research_run=400, image_job=500)
}

# Cost weights (default app-wide)
UNIT_COSTS = {
    UnitType.UTILITY_CALL: 0.2,
    UnitType.CHAT_TURN: 1.0,
    UnitType.RESEARCH_RUN: 2.0,
    UnitType.IMAGE_JOB: 5.0,
    UnitType.COMPONENT_GEN: 1.0
}

class QuotaExceededError(Exception):
    pass

class UsageGuard:
    """
    Central guard for enforcing usage limits.
    """
    def __init__(self, project_dir: str, user_id: str = "cli_user", tier: UserTier = UserTier.FREE):
        self.project_dir = project_dir
        self.user_id = user_id
        self.tier = tier
        self.db = get_project_db(project_dir)

    def _get_conn(self):
        return self.db.connect()

    def check_limit(self, unit: UnitType, cost: float = None) -> bool:
        """
        Check if the action is allowed. Raises QuotaExceededError if not.
        """
        if cost is None:
            cost = UNIT_COSTS.get(unit, 1.0)
            
        limits = TIER_CONFIGS[self.tier]
        limit_val = getattr(limits, unit.value, float('inf'))
        
        # Calculate current usage (simple daily reset logic for "Free", monthly for "Pro" could be added)
        # For simplicity, we implement a "total usage ever" check or "daily" check.
        # Let's do Daily for Free, Monthly for Pro?
        # To keep it "clean and production ready" but simple: Just implemented simple "since start" or "last 24h" logic?
        # The prompt says: "Free: 20/day".
        
        # Let's count usage in last 24 hours
        conn = self._get_conn()
        try:
            cur = conn.execute("""
                SELECT SUM(cost) FROM usage_events 
                WHERE user_id = ? AND unit_type = ? 
                AND timestamp > datetime('now', '-1 day')
            """, (self.user_id, unit.value))
            
            used = cur.fetchone()[0] or 0.0
        finally:
            conn.close()
        
        if used + cost > limit_val:
            logger.warning(f"Quota exceeded for {unit.value}: Used {used}, Limit {limit_val}, Cost {cost}")
            raise QuotaExceededError(f"Usage limit reached for {unit.value}. Used: {used}/{limit_val} (last 24h).")
            
        return True

    def record_usage(self, unit: UnitType, cost: float = None) -> None:
        """
        Log usage after successful execution.
        """
        if cost is None:
            cost = UNIT_COSTS.get(unit, 1.0)
            
        conn = self._get_conn()
        try:
            # We use project name as project_id implicitly via the DB file location
            # usage_events table has a project_id column, we can use the dirname
            project_id = os.path.basename(self.project_dir)
            
            conn.execute("""
                INSERT INTO usage_events (user_id, project_id, unit_type, cost)
                VALUES (?, ?, ?, ?)
            """, (self.user_id, project_id, unit.value, cost))
            conn.commit()
            logger.info(f"Recorded usage: {unit.value} (cost={cost})")
        except Exception as e:
            logger.error(f"Failed to record usage: {e}")
        finally:
            conn.close()

    def get_status(self) -> Dict[str, Dict]:
        """
        Returns usage stats for all units (last 24h).
        """
        conn = self._get_conn()
        limits = TIER_CONFIGS[self.tier]
        status = {}
        
        try:
            for unit in UnitType:
                if unit == UnitType.UTILITY_CALL: continue # Usually uncapped or internal
                
                cur = conn.execute("""
                    SELECT SUM(cost) FROM usage_events 
                    WHERE user_id = ? AND unit_type = ? 
                    AND timestamp > datetime('now', '-1 day')
                """, (self.user_id, unit.value))
                used = cur.fetchone()[0] or 0.0
                limit_val = getattr(limits, unit.value, float('inf'))
                
                status[unit.value] = {
                    "used": used,
                    "limit": limit_val,
                    "remaining": max(0, limit_val - used)
                }
        finally:
            conn.close()
        return status
