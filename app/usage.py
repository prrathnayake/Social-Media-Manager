import os
import sqlite3
from enum import Enum, auto
from typing import Dict, Optional, Tuple
from dataclasses import dataclass
from app.db import get_project_db
from app.system_db import get_system_conn
from app.logger import get_logger
from app.repositories import DEFAULT_PROJECT_NAME
from app.context import get_user_id, get_project_dir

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
    # File ops
    file_op: int
    pdf_extract: int
    image_convert: int

TIER_CONFIGS = {
    UserTier.FREE: UsageLimits(
        chat_turn=20, component_gen=30, research_run=6, image_job=5,
        file_op=10, pdf_extract=5, image_convert=10
    ),
    UserTier.PRO: UsageLimits(
        chat_turn=300, component_gen=500, research_run=100, image_job=100,
        file_op=100, pdf_extract=50, image_convert=100
    ),
    UserTier.TEAM: UsageLimits(
        chat_turn=1000, component_gen=2000, research_run=400, image_job=500,
        file_op=500, pdf_extract=200, image_convert=500
    )
}

# Cost weights (default app-wide)
UNIT_COSTS = {
    UnitType.UTILITY_CALL: 0.2,
    UnitType.CHAT_TURN: 1.0,
    UnitType.RESEARCH_RUN: 2.0,
    UnitType.IMAGE_JOB: 5.0,
    UnitType.COMPONENT_GEN: 1.0,
    UnitType.FILE_OP: 1.0,
    UnitType.PDF_EXTRACT: 2.0,
    UnitType.IMAGE_CONVERT: 1.0
}

class QuotaExceededError(Exception):
    pass

class UsageGuard:
    """
    Central guard for enforcing usage limits and credit consumption.
    """
    def __init__(self, project_dir: str = None, user_id: str = None, tier: UserTier = UserTier.FREE):
        self.project_dir = project_dir or get_project_dir() or os.getcwd()
        self.user_id = user_id or get_user_id()
        self.tier = tier
    
    def _get_conn(self):
        return get_system_conn()

    def renew_credits_if_due(self) -> None:
        """
        Check if renewal date has passed. If so, reset credits to plan limit.
        """
        from app.pricing import get_plan_config
        conn = self._get_conn()
        try:
            # Get current renewal info
            cur = conn.execute("SELECT tier, last_renewal_date, credit_balance FROM users WHERE id = ?", (self.user_id,))
            row = cur.fetchone()
            if not row: return # User likely local_user without full setup or race condition

            tier_str, last_renewal, current_balance = row
            
            # Parse date
            import datetime
            # handle string format from sqlite
            # format: YYYY-MM-DD HH:MM:SS
            try:
                last_date = datetime.datetime.strptime(last_renewal, "%Y-%m-%d %H:%M:%S")
            except (ValueError, TypeError):
                # If null or invalid, assume now requires set
                last_date = datetime.datetime.min

            now = datetime.datetime.now()
            days_diff = (now - last_date).days
            
            if days_diff >= 30:
                # Renewal due
                plan = get_plan_config(tier_str)
                new_balance = max(current_balance, plan.monthly_credits) # Rollover? Or Reset?
                # Decision: Reset to monthly limit, but if they have excess (purchased?), maybe keep?
                # Simple policy: Reset to plan max. If existing > max, don't reduce? 
                # Better: Set to plan.monthly_credits.
                # User asked for "renewing". Usually means "refilled to X". 
                refill_amount = plan.monthly_credits
                
                # Update
                conn.execute("""
                    UPDATE users 
                    SET credit_balance = ?, last_renewal_date = ?
                    WHERE id = ?
                """, (refill_amount, now, self.user_id))
                conn.commit()
                logger.info(f"Renewed credits for {self.user_id}: {refill_amount}")
        except Exception as e:
            logger.error(f"Credit renewal check failed: {e}")
        finally:
            conn.close()

    def check_limit(self, unit: UnitType, cost: float = None) -> bool:
        """
        Check if user has enough credits. Raises QuotaExceededError if not.
        Autochecks renewal first.
        """
        from app.pricing import UnitCost
        
        # 1. Renewal Check
        self.renew_credits_if_due()
        
        if cost is None:
            # Map unit to cost enum
            # UnitType keys match UnitCost keys
            try:
                cost_enum = getattr(UnitCost, unit.name)
                cost = cost_enum.value
            except AttributeError:
                cost = 1.0 # Default fallback
            
        conn = self._get_conn()
        try:
            cur = conn.execute("SELECT credit_balance FROM users WHERE id = ?", (self.user_id,))
            row = cur.fetchone()
            balance = row[0] if row else 0.0
            
            if balance < cost:
                raise QuotaExceededError(f"Insufficient credits. Required: {cost}, Available: {balance}")
            
            return True
        finally:
            conn.close()

    def record_usage(self, unit: UnitType, cost: float = None) -> None:
        """
        Deduct credits and log usage event.
        """
        from app.pricing import UnitCost
        
        if cost is None:
            try:
                cost_enum = getattr(UnitCost, unit.name)
                cost = cost_enum.value
            except AttributeError:
                cost = 1.0

        conn = self._get_conn()
        try:
            project_id = os.path.basename(self.project_dir)
            
            # Transaction: Deduct and Log
            # sqlite default mode is transaction implicit? 
            # We want atomic.
            
            conn.execute("BEGIN TRANSACTION")
            
            # Deduct
            conn.execute("""
                UPDATE users SET credit_balance = credit_balance - ? WHERE id = ?
            """, (cost, self.user_id))
            
            # Log
            conn.execute("""
                INSERT INTO global_usage_events (user_id, project_id, unit_type, cost)
                VALUES (?, ?, ?, ?)
            """, (self.user_id, project_id, unit.value, cost))
            
            conn.commit()
            logger.info(f"Deducted {cost} credits for {unit.value}")
            
        except Exception as e:
            conn.rollback()
            logger.error(f"Failed to record usage: {e}")
        finally:
            conn.close()

    def get_status(self) -> Dict[str, Dict]:
        """
        Returns credit status.
        """
        conn = self._get_conn()
        status = {}
        try:
            cur = conn.execute("SELECT credit_balance, tier, last_renewal_date FROM users WHERE id = ?", (self.user_id,))
            row = cur.fetchone()
            if row:
                status["credits"] = {
                    "balance": row[0],
                    "tier": row[1],
                    "last_renewal": row[2]
                }
            else:
                status["credits"] = {"balance": 0.0, "error": "User not found"}
        finally:
            conn.close()
        return status
