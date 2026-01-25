import unittest
import sqlite3
from memory.core import MemoryStore

class TestMemoryArchival(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.store = MemoryStore(self.conn)
        
    def test_archive_memory(self):
        # Add active
        self.store.add_organic_memory("Fact 1", source="agent")
        
        # Verify active
        self.assertEqual(len(self.store.list_active_memories()), 1)
        
        # Get ID
        mem_id = self.store.list_active_memories()[0][0]
        
        # Archive
        success = self.store.archive_memory(mem_id, "Outdated")
        self.assertTrue(success)
        
        # Verify inactive
        self.assertEqual(len(self.store.list_active_memories()), 0)
        
        # Verify data fields
        cur = self.conn.execute("SELECT is_active, archived_reason, archived_at FROM organic_memories WHERE id=?", (mem_id,))
        row = cur.fetchone()
        self.assertEqual(row[0], 0) # is_active
        self.assertEqual(row[1], "Outdated") # reason
        self.assertIsNotNone(row[2]) # timestamp exists

if __name__ == '__main__':
    unittest.main()
