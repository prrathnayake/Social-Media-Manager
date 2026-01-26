"""
Live Verification Test for Organic Memory System (FAISS + SQLite)
- Verifies persistence in SQLite
- Verifies semantic retrieval in FAISS
- Verifies index rebuilding
"""
import unittest
import os
import shutil
import tempfile
from memory.core import MemoryStore
from memory.organic import OrganicMemory
from app.config import settings

class TestOrganicMemoryLive(unittest.TestCase):
    def setUp(self):
        # Create temporary project directory
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "project.sqlite3")
        self.store = MemoryStore(self.db_path)
        
        # We need a real API key for embedings if we want to test FAISS truly,
        # otherwise we mock the embeddings.
        # Given this is a local environment, session might have API key.
        self.api_key = os.getenv("OPENAI_API_KEY")
        
        if not self.api_key:
            self.skipTest("No OPENAI_API_KEY found in environment. Cannot test real FAISS.")

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_end_to_end_memory_flow(self):
        """Test adding a memory and retrieving it semantically."""
        # 1. Initialize OrganicMemory
        om = OrganicMemory(self.temp_dir, self.api_key, self.store)
        
        # 2. Add various memories
        m1 = "The user's brand name is 'Nano Banana'."
        m2 = "The target audience for this project is 'Gen Z surfers'."
        m3 = "Preferred logo style: Minimalist outline."
        
        om.add_memory(m1, mem_type="brand_rule")
        om.add_memory(m2, mem_type="audience")
        om.add_memory(m3, mem_type="preference")
        
        # 3. Verify SQLite persistence
        all_db = self.store.get_all_memories()
        self.assertEqual(len(all_db), 3)
        self.assertIn(m1, all_db)
        
        # 4. Semantic Search
        # Search for brand info
        results = om.search("What is my brand called?")
        self.assertTrue(any("Nano Banana" in r for r in results), f"Expected brand name in results: {results}")
        
        # Search for audience
        results = om.search("Who are we targeting?")
        self.assertTrue(any("Gen Z" in r for r in results), f"Expected audience in results: {results}")

    def test_index_rebuild(self):
        """Test that FAISS index can be rebuilt from SQLite."""
        # 1. Manually add to DB but not FAISS
        m_hidden = "This memory was added while FAISS was offline."
        self.store.add_organic_memory(m_hidden)
        
        # 2. Initialize OrganicMemory - should trigger _load_or_rebuild
        om = OrganicMemory(self.temp_dir, self.api_key, self.store)
        
        # 3. Search - should find it because of rebuild
        results = om.search("What happened while offline?")
        self.assertTrue(any("offline" in r for r in results), f"Expected hidden memory in results: {results}")

    def test_deletion_and_search_exclusion(self):
        """Test that forgotten memories are removed from both DB and FAISS."""
        om = OrganicMemory(self.temp_dir, self.api_key, self.store)
        m_trash = "This is a temporary fact that should be deleted."
        om.add_memory(m_trash)
        
        # Verify it exists
        self.assertIn(m_trash, om.search("temporary fact"))
        
        # Delete
        success = om.forget_memory(m_trash)
        self.assertTrue(success)
        
        # Verify it's gone from DB
        self.assertNotIn(m_trash, self.store.get_all_memories())
        
        # Verify it's gone from search results
        results = om.search("temporary fact")
        self.assertNotIn(m_trash, results)

if __name__ == "__main__":
    unittest.main()
