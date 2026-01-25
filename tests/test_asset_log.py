import unittest
import sqlite3
import json
from memory.core import MemoryStore
from app.assets import AssetManager

class TestAssetLog(unittest.TestCase):
    def setUp(self):
        # In-memory DB
        self.conn = sqlite3.connect(":memory:")
        self.store = MemoryStore(self.conn)
        self.assets = AssetManager(self.store)
        
    def test_log_and_retrieve_asset(self):
        meta = {"style": "modern"}
        id = self.assets.log_generated_asset("image", "http://img.com/1", meta)
        
        # Verify Pending by default
        # find_reusable returns None for pending
        found = self.assets.find_reusable_asset("image")
        self.assertIsNone(found)
        
        # Approve
        self.assets.approve_asset(id)
        
        # Verify Found
        found = self.assets.find_reusable_asset("image")
        self.assertIsNotNone(found)
        self.assertEqual(found["content"], "http://img.com/1")
        self.assertEqual(found["status"], "approved")

    def test_reject_blocks_reuse(self):
        id = self.assets.log_generated_asset("post", "Bad post", {})
        self.assets.reject_asset(id)
        
        found = self.assets.find_reusable_asset("post")
        self.assertIsNone(found)

    def test_lineage(self):
        parent_id = self.assets.log_generated_asset("image", "parent.jpg", {})
        child_id = self.assets.log_generated_asset("image", "child.jpg", {}, parent_id=parent_id)
        
        # Check integrity
        cur = self.conn.execute("SELECT parent_asset_id FROM asset_log WHERE id=?", (child_id,))
        row = cur.fetchone()
        self.assertEqual(row[0], parent_id)

if __name__ == '__main__':
    unittest.main()
