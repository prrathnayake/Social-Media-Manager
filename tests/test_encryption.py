"""
Test Data Security (Encryption)
Covers:
1. EncryptionManager functionality (encrypt/decrypt)
2. MemoryStore integration (data stored encrypted, retrieved decrypted)
"""
import unittest
import sqlite3
import os
from unittest.mock import MagicMock, patch
from cryptography.fernet import Fernet

# Ensure configs are loaded
from app.config import settings

# We need a key to test
TEST_KEY = Fernet.generate_key().decode()

class TestEncryption(unittest.TestCase):
    
    def setUp(self):
        # Manually set key on the singleton settings object
        self._original_key = getattr(settings, 'encryption_key', '')
        settings.encryption_key = TEST_KEY
        
        # Reload security module to pick up the key
        import app.security
        from importlib import reload
        reload(app.security)
        self.crypto = app.security.EncryptionManager()
        
        # Setup temp file DB
        import tempfile, hashlib
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "encrypted.sqlite3")
        
        # Initialize Store (creates schema)
        from memory.core import MemoryStore
        self.store = MemoryStore(self.db_path)
        
        # Connection for raw inspection
        self.conn = sqlite3.connect(self.db_path)
        
    def tearDown(self):
        # Restore key
        settings.encryption_key = self._original_key
        self.conn.close()
        import shutil
        try:
            shutil.rmtree(self.test_dir, ignore_errors=True)
        except: pass

    def test_crypto_manager(self):
        """Test basic encryption/decryption"""
        plain = "Secret Data"
        cipher = self.crypto.encrypt(plain)
        
        self.assertNotEqual(plain, cipher)
        self.assertNotEqual(cipher, "")
        
        decrypted = self.crypto.decrypt(cipher)
        self.assertEqual(plain, decrypted)

    def test_memory_store_messages(self):
        """Verify messages are encrypted in DB but decrypted on retrieval"""
        
        # 1. Add Message (Should Encrypt)
        self.store.add_message("123", "user", "My Credit Card")
        
        # 2. Check Raw DB (Should be encrypted)
        cur = self.conn.execute("SELECT content FROM messages WHERE conversation_id='123'")
        raw_content = cur.fetchone()[0]
        self.assertNotEqual(raw_content, "My Credit Card")
        self.assertTrue(len(raw_content) > 20) # Cipher text is longer
        
        # 3. Check Retrieval (Should be decrypted)
        msgs = self.store.get_recent("123", 10)
        self.assertEqual(msgs[0][1], "My Credit Card")

    def test_memory_store_organic(self):
        """Verify organic memories are encrypted"""
        
        # 1. Add Memory
        self.store.add_organic_memory("I live in Paris", importance=5)
        
        # 2. Check Raw DB
        cur = self.conn.execute("SELECT content FROM organic_memories")
        raw_content = cur.fetchone()[0]
        self.assertNotEqual(raw_content, "I live in Paris")
        
        # 3. Check Listing (Should be decrypted)
        active = self.store.list_active_memories()
        self.assertEqual(active[0][1], "I live in Paris")

    def test_delete_organic_by_content(self):
        """Test soft delete works even with non-deterministic encryption"""
        
        self.store.add_organic_memory("Delete Me")
        
        # Should verify it exists
        active = self.store.list_active_memories()
        self.assertEqual(len(active), 1)
        
        # Delete
        success = self.store.delete_organic_memory("Delete Me")
        self.assertTrue(success)
        
        # Verify gone
        active = self.store.list_active_memories()
        self.assertEqual(len(active), 0)

if __name__ == '__main__':
    unittest.main()
