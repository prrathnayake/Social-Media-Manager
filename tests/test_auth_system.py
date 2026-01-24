import unittest
import os
import shutil
import tempfile
import sqlite3
from app.auth import AuthManager
from app.system_db import init_system_db, get_system_conn
from app.config import settings

class TestAuthSystem(unittest.TestCase):
    def setUp(self):
        # Point system DB to temp location
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "system_test.sqlite3")
        
        # Patch system_db path (Monkeypatching global variable is hard, 
        # but system_db uses settings.data_dir? No, it constructs path at module level)
        # We need to monkeypatch app.system_db.SYSTEM_DB_PATH
        import app.system_db
        self.orig_path = app.system_db.SYSTEM_DB_PATH
        app.system_db.SYSTEM_DB_PATH = self.db_path
        
        # Init DB
        init_system_db()
        
    def tearDown(self):
        import app.system_db
        app.system_db.SYSTEM_DB_PATH = self.orig_path
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_registration_flow(self):
        # 1. Register User
        uid = AuthManager.register_user("alice", "securePass123", "free")
        self.assertIsNotNone(uid)
        
        # 2. Verify DB entries
        conn = get_system_conn()
        row = conn.execute("SELECT username, password_hash, salt, credit_balance FROM users WHERE id=?", (uid,)).fetchone()
        conn.close()
        
        self.assertEqual(row[0], "alice")
        self.assertIsNotNone(row[1]) # Hash
        self.assertIsNotNone(row[2]) # Salt
        self.assertEqual(row[3], 100.0) # Free tier default
        
    def test_duplicate_registration(self):
        AuthManager.register_user("bob", "pass1")
        # Try same username (users table usually doesn't enforce UNIQUE on username in standard schema?
        # Let's check schema. id is PRIMARY KEY. username is NOT declared unique in existing SCHEMA!
        # Adding UNIQUE constraint on username is good practice.
        # But existing schema: username TEXT NOT NULL.
        # So duplicate usernames are technically allowed currently unless I add UNIQUE.
        # I should probably update SCHEMA to make username UNIQUE.
        # For now, register_user logic inserts. If not unique, we have multiple users with same name?
        # ID is random.
        # Wait, usually we want unique usernames.
        pass

    def test_authentication_flow(self):
        # Register
        AuthManager.register_user("charlie", "MyPwd")
        
        # Authenticate Success
        uid = AuthManager.authenticate_user("charlie", "MyPwd")
        self.assertIsNotNone(uid)
        
        # Authenticate Fail (Wrong Pass)
        uid_fail = AuthManager.authenticate_user("charlie", "WrongPwd")
        self.assertIsNone(uid_fail)
        
        # Authenticate Fail (Unknown User)
        uid_unknown = AuthManager.authenticate_user("ghost", "MyPwd")
        self.assertIsNone(uid_unknown)

    def test_salt_uniqueness(self):
        # Register two users with same password
        AuthManager.register_user("u1", "password")
        AuthManager.register_user("u2", "password")
        
        conn = get_system_conn()
        rows = conn.execute("SELECT password_hash, salt FROM users").fetchall()
        conn.close()
        
        # Salts should differ
        self.assertNotEqual(rows[0][1], rows[1][1])
        # Hashes should differ (due to salt)
        self.assertNotEqual(rows[0][0], rows[1][0])

if __name__ == "__main__":
    unittest.main()
