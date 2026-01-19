"""
Security Module
Handles encryption and decryption of sensitive data using Fernet (AES).
"""
from cryptography.fernet import Fernet
from app.config import settings
from app.logger import get_logger

logger = get_logger()

class EncryptionManager:
    """
    Manages symmetric encryption for the application.
    """
    def __init__(self):
        self.key = settings.encryption_key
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
            logger.warning("No ENCRYPTION_KEY found. Data will be stored in plain text.")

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

# Global instance
crypto = EncryptionManager()
