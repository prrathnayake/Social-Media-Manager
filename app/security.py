"""
Security Module
Handles encryption and decryption of sensitive data using Fernet (AES).
"""
import os
from dataclasses import dataclass
from cryptography.fernet import Fernet
from app.config import settings
from app.logger import get_logger

logger = get_logger()

@dataclass
class SecurityConfig:
    ALLOWED_EXTENSIONS = {'.txt', '.pdf', '.md', '.csv', '.json', '.png', '.jpg', '.jpeg', '.webp'}
    MAX_FILE_SIZE_MB = 25

class EncryptionManager:
    """
    Manages symmetric encryption for the application.
    """
    _warning_logged = False

    def __init__(self):
        # Robust access to encryption key (handle potential Pydantic/import issues)
        self.key = getattr(settings, "encryption_key", os.getenv("ENCRYPTION_KEY"))
        self.cipher = None
        self.enabled = False
        
        if self.key:
            try:
                self.cipher = Fernet(self.key.encode())
                self.enabled = True
                logger.info("Encryption enabled.")
            except Exception as e:
                logger.error(f"Invalid encryption key: {e}")
        else:
            if not EncryptionManager._warning_logged:
                logger.warning("No ENCRYPTION_KEY found. Data will be stored in plain text.")
                EncryptionManager._warning_logged = True

    def encrypt(self, plain_text: str) -> str:
        """
        Encrypt a string. Returns the cipher text as a string.
        If encryption is disabled, returns valid plain text.
        """
        if not self.enabled or not plain_text:
            return plain_text
            
        try:
            # Fernet encrypts bytes -> bytes
            encrypted_bytes = self.cipher.encrypt(plain_text.encode())
            # We must return string for DB storage
            return encrypted_bytes.decode()
        except Exception as e:
            logger.error(f"Encryption failed: {e}")
            return plain_text

    def decrypt(self, cipher_text: str) -> str:
        """
        Decrypt a string. Returns the plain text.
        If decryption fails (e.g. invalid token, wrong key), returns original text.
        """
        if not self.enabled or not cipher_text:
            return cipher_text
            
        try:
            decrypted_bytes = self.cipher.decrypt(cipher_text.encode())
            return decrypted_bytes.decode()
        except Exception:
            # This happens if:
            # 1. Data wasn't encrypted (legacy data)
            # 2. Key is wrong
            # Fallback to returning raw text (assuming it's plain)
            return cipher_text

from pathlib import Path

def jail_path(root: str, relative_path: str) -> str:
    """
    Safely resolves path ensuring it stays within root directory.
    Uses strict commonpath check to prevent traversal.
    """
    root_path = Path(root).resolve()
    
    # Treat absolute paths as relative to root by stripping anchor
    # e.g. /etc/passwd -> etc/passwd
    # This prevents os.path.join from resetting to root of filesystem
    clean_relative = relative_path.lstrip(os.sep)
    if os.path.isabs(relative_path):
        # Handle cases where lstrip might not catch drive letters on Windows if not careful,
        # though Path(x).is_absolute() usually implies root anchor.
        # For simple robustness:
        clean_relative = Path(relative_path).name # This might be too aggressive if we want subdirs.
        # Better:
        try:
             clean_relative = Path(relative_path).relative_to(Path(relative_path).anchor)
        except:
             pass 

    # Robust join: 
    # If Input is "sub/file", we join. 
    # If Input is "/sub/file", we want "root/sub/file".
    # simple lstrip of os.sep is usually sufficient for non-drive paths.
    
    cand_path = (root_path / relative_path.lstrip(os.sep)).resolve()
    
    # Check Common Path
    try:
        if os.path.commonpath([root_path, cand_path]) != str(root_path):
            raise ValueError(f"Security: Path escapes jail. {cand_path} is not inside {root_path}")
    except ValueError:
        raise ValueError(f"Security: Path escapes jail (Drive mismatch or other error). {cand_path} vs {root_path}")
        
    return str(cand_path)

def safe_join(root: str, *paths: str) -> str:
    """
    Safely join one or more path components to the root, ensuring confinement.
    Wrapper around jail_path.
    """
    if not paths:
        return str(Path(root).resolve())
    
    payload = os.path.join(*paths)
    return jail_path(root, payload)

def validate_file_type(filename: str) -> bool:
    """
    Check if file extension is allowed.
    """
    _, ext = os.path.splitext(filename.lower())
    if ext not in SecurityConfig.ALLOWED_EXTENSIONS:
        raise ValueError(f"Security: File extension {ext} not allowed. Whitelist: {SecurityConfig.ALLOWED_EXTENSIONS}")
    return True

# Global instance
crypto = EncryptionManager()

import json
import datetime

class SecurityLogger:
    """
    Dedicated logger for security-relevant events.
    Writes to a separate audit log file.
    """
    def __init__(self, log_file: str = "logs/audit.jsonl"):
        self.log_file = log_file
        os.makedirs(os.path.dirname(log_file), exist_ok=True)

    def log_event(self, event_type: str, user_id: str = "cli_user", details: dict = None):
        """
        Log a security event.
        
        Args:
            event_type: e.g. "FILE_UPLOAD", "SCOPE_VIOLATION", "AUTH_FAIL"
            user_id: Identifier of the user
            details: dict of event specifics (will be scrubbed of secrets)
        """
        if details is None: details = {}
        
        entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "event_type": event_type,
            "user_id": user_id,
            "details": self._scrub(details)
        }
        
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            logger.error(f"Failed to write audit log: {e}")

    def _scrub(self, data: dict) -> dict:
        """Remove sensitive keys from log payload."""
        sensitive_keys = {"api_key", "password", "secret", "token", "key"}
        clean = {}
        for k, v in data.items():
            if any(s in k.lower() for s in sensitive_keys):
                clean[k] = "***REDACTED***"
            else:
                clean[k] = v
        return clean

audit_log = SecurityLogger()
