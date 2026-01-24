import os
import sys
import unittest
import sqlite3
from datetime import datetime
from memory.core import MemoryStore

# Add custom path to sys.path to ensure modules can be found
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

class TestMemoryUpgrade(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "test.sqlite3")
        self.store = MemoryStore(self.db_path)
        self.conn = sqlite3.connect(self.db_path) # For verification queries
        
    def tearDown(self):
        self.conn.close()
        import shutil
        try:
            shutil.rmtree(self.test_dir)
        except: pass
        
    def test_schema_migration(self):
        # Check columns exist
        cur = self.conn.execute("PRAGMA table_info(organic_memories)")
        columns = [row[1] for row in cur.fetchall()]
        self.assertIn("importance", columns)
        self.assertIn("expires_at", columns)
        
    def test_add_memory_with_rating(self):
        # Add memory with rating
        self.store.add_organic_memory(
            "User loves dark mode", 
            source="user", 
            mem_type="preference", 
            importance=5
        )
        
        # Verify
        cur = self.conn.execute("SELECT content, importance FROM organic_memories WHERE importance=5")
        row = cur.fetchone()
        self.assertEqual(row[0], "User loves dark mode")
        self.assertEqual(row[1], 5)

if __name__ == "__main__":
    unittest.main()
