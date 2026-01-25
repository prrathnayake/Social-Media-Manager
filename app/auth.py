"""
Authentication Manager
Handles secure user registration, login, and identity management.
Uses PBKDF2-HMAC-SHA256 for password hashing with per-user salts.
"""
import hashlib
import os
import secrets
from typing import Optional, Tuple
from app.system_db import get_system_conn
from app.pricing import get_plan_config
from app.logger import get_logger
from datetime import datetime

logger = get_logger()

class AuthManager:
    """
    Manages user authentication and registration.
    """
    
    @staticmethod
    def hash_password(password: str, salt: bytes = None) -> Tuple[bytes, bytes]:
        """
        Hash a password using PBKDF2.
        Returns (key, salt).
        If salt is not provided, generates a new random 32-byte salt.
        """
        if salt is None:
            salt = os.urandom(32)
            
        # PBKDF2-HMAC-SHA256
        # 100,000 iterations is a reasonable baseline for 2024/2025
        key = hashlib.pbkdf2_hmac(
            'sha256',
            password.encode('utf-8'),
            salt,
            100000 
        )
        return key, salt

    @staticmethod
    def register_user(username: str, password: str, tier: str = "free") -> Optional[str]:
        """
        Register a new user.
        Returns user_id if successful, None if username taken.
        """
        user_id = f"u-{secrets.token_hex(4)}"
        key, salt = AuthManager.hash_password(password)
        
        # Initial credits from plan
        plan = get_plan_config(tier)
        initial_credits = plan.monthly_credits
        
        conn = get_system_conn()
        try:
            conn.execute("""
                INSERT INTO users (
                    id, username, password_hash, salt, tier, 
                    credit_balance, total_credits_purchased, 
                    last_renewal_date, plan_start_date
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
            """, (
                user_id, username, key, salt, tier,
                initial_credits, 0.0
            ))
            conn.commit()
            logger.info(f"Registered user {username} ({user_id}) on {tier} tier")
            return user_id
        except Exception as e:
            logger.error(f"Registration failed: {e}")
            return None
        finally:
            conn.close()

    @staticmethod
    def authenticate_user(username: str, password: str) -> Optional[str]:
        """
        Authenticate a user.
        Returns user_id if valid, None otherwise.
        """
        conn = get_system_conn()
        try:
            cur = conn.execute("SELECT id, password_hash, salt FROM users WHERE username = ?", (username,))
            row = cur.fetchone()
            
            if not row:
                return None
            
            user_id, stored_hash, stored_salt = row
            
            if not stored_hash or not stored_salt:
                # User exists but has no password (e.g. legacy 'local_user')
                # Fail auth for security, or handle migration?
                logger.warning(f"User {username} has no password set.")
                return None
                
            # Verify
            derived_key, _ = AuthManager.hash_password(password, stored_salt)
            
            if secrets.compare_digest(derived_key, stored_hash):
                return user_id
            else:
                return None
        finally:
            conn.close()

    @staticmethod
    def update_tier(user_id: str, new_tier: str) -> bool:
        """
        Change user plan. 
        Note: This resets renewal date and credits to the NEW plan's amount immediately.
        Effectively a 'restart plan' action.
        """
        plan = get_plan_config(new_tier)
        conn = get_system_conn()
        try:
            conn.execute("""
                UPDATE users 
                SET tier = ?, 
                    credit_balance = ?,
                    last_renewal_date = datetime('now'),
                    plan_start_date = datetime('now')
                WHERE id = ?
            """, (new_tier, plan.monthly_credits, user_id))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Tier update failed: {e}")
            return False
        finally:
            conn.close()
    
    @staticmethod
    def get_profile(user_id: str) -> dict:
        """
        Get user profile details.
        Returns dict with username, tier, credits, created_at, etc.
        """
        conn = get_system_conn()
        try:
            cur = conn.execute("""
                SELECT username, tier, credit_balance, total_credits_purchased, 
                       last_renewal_date, plan_start_date, created_at
                FROM users WHERE id = ?
            """, (user_id,))
            row = cur.fetchone()
            
            if not row:
                return {}
            
            return {
                "user_id": user_id,
                "username": row[0],
                "tier": row[1],
                "credit_balance": row[2] or 0.0,
                "total_purchased": row[3] or 0.0,
                "last_renewal": row[4],
                "plan_start": row[5],
                "created_at": row[6]
            }
        finally:
            conn.close()
    
    @staticmethod
    def update_username(user_id: str, new_username: str) -> bool:
        """Update user's display name."""
        conn = get_system_conn()
        try:
            conn.execute("UPDATE users SET username = ? WHERE id = ?", (new_username, user_id))
            conn.commit()
            logger.info(f"Updated username for {user_id} to {new_username}")
            return True
        except Exception as e:
            logger.error(f"Failed to update username: {e}")
            return False
        finally:
            conn.close()

from functools import wraps
from app.context import get_user_id

class AuthenticationError(Exception):
    """Raised when authentication is required but missing."""
    pass

def requires_auth(func):
    """
    Decorator to enforce authentication.
    Checks if a valid user_id is present in the context.
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        user_id = get_user_id()
        if not user_id:
            raise AuthenticationError("This operation requires authentication. Please logging in.")
        # Could verify against DB here if paranoid, but context implies verified session.
        return func(*args, **kwargs)
    return wrapper
