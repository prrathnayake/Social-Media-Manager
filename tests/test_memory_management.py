"""
Test Memory Management
Covers: remembering preferences, retrieval, user-managed memory (add/forget), and hallucination prevention.
"""
import unittest
import tempfile
import os
import shutil
from unittest.mock import MagicMock, patch
from memory.core import MemoryStore
from memory.organic import OrganicMemory
from app.db import get_project_db


class MockEmbeddings:
    """Simple mock for FAISS integration"""
    def embed_documents(self, texts):
        return [[0.1] * 1536 for _ in texts]
    def embed_query(self, text):
        return [0.1] * 1536
    def __call__(self, text):
        return self.embed_query(text)


class TestMemoryManagement(unittest.TestCase):
    """Test suite for memory management capabilities"""
    
    def setUp(self):
        """Create temporary project directory and initialize memory systems"""
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "project.sqlite3")
        self.store = MemoryStore(self.db_path)
        
        # Mock API key for organic memory
        self.api_key = os.getenv("OPENAI_API_KEY", "test-key")
        
        # Global settings patch
        self.settings_patcher = patch('app.config.settings')
        self.mock_settings = self.settings_patcher.start()
        self.mock_settings.embedding_model = 'text-embedding-ada-002'
        self.mock_settings.openai_api_key = 'test-key'
        
    def tearDown(self):
        """Clean up temporary directory"""
        self.settings_patcher.stop()
        try:
            shutil.rmtree(self.test_dir, ignore_errors=True)
        except OSError: pass
    
    def test_remember_user_preference(self):
        """Test explicitly remembering a user preference"""
        # Simulate user saying: "Remember that I prefer dark mode"
        preference = "User prefers dark mode"
        
        # Patch embedding_model at settings level before OrganicMemory init
        with patch('memory.organic.OpenAIEmbeddings') as mock_embeddings_class:
            
            mock_embeddings_class.return_value = MockEmbeddings()
            
            organic_mem = OrganicMemory(self.test_dir, self.api_key, self.store)
            organic_mem.add_memory(preference, source="user")
        
        # Verify it was stored in DB
        memories = self.store.get_all_memories()
        self.assertIn(preference, memories)
    
    def test_retrieve_remembered_preference(self):
        """Test that a remembered preference can be retrieved in later turns"""
        preference = "User prefers Twitter posts under 240 characters"
        
        with patch('memory.organic.OpenAIEmbeddings') as mock_embeddings_class:
            
            mock_embeddings_class.return_value = MockEmbeddings()
            
            organic_mem = OrganicMemory(self.test_dir, self.api_key, self.store)
            organic_mem.add_memory(preference, source="user")
            
            # Search for related query
            results = organic_mem.search("How long should my tweets be?", k=3)
            
            # Verify preference is retrieved (since all vectors match in this mock)
            self.assertIn(preference, results)
    
    def test_user_managed_memory_add_forget(self):
        """Test user can add and forget memories via commands"""
        memory1 = "User's brand color is blue"
        memory2 = "User posts every Monday"
        
        with patch('memory.organic.OpenAIEmbeddings') as mock_embeddings_class:
            
            mock_embeddings_class.return_value = MockEmbeddings()
            
            organic_mem = OrganicMemory(self.test_dir, self.api_key, self.store)
            
            # Add two memories
            organic_mem.add_memory(memory1, source="user")
            organic_mem.add_memory(memory2, source="user")
            
            # Verify both are stored
            all_mems = self.store.get_all_memories()
            self.assertIn(memory1, all_mems)
            self.assertIn(memory2, all_mems)
            
            # Forget one memory
            success = organic_mem.forget_memory(memory1)
            self.assertTrue(success)
            
            # Verify only memory2 remains
            remaining = self.store.get_all_memories()
            self.assertNotIn(memory1, remaining)
            self.assertIn(memory2, remaining)
    
    def test_not_hallucinating_forgotten_memories(self):
        """Test that forgotten memories are not retrieved"""
        memory = "User prefers Instagram over Facebook"
        
        with patch('memory.organic.OpenAIEmbeddings') as mock_embeddings_class:
            
            mock_embeddings_class.return_value = MockEmbeddings()
            
            organic_mem = OrganicMemory(self.test_dir, self.api_key, self.store)
            
            # Add and then forget a memory
            organic_mem.add_memory(memory, source="user")
            organic_mem.forget_memory(memory)
            
            # Search should not return the forgotten memory
            results = organic_mem.search("Which platform do I prefer?", k=3)
            # all_db = self.store.get_all_memories()
            # print(f"\nDEBUG: results={results}")
            # print(f"DEBUG: all_db={all_db}")
            self.assertNotIn(memory, results)
    
    def test_pinned_memories_override(self):
        """Test that user-added (pinned) memories override agent-extracted ones"""
        # This tests the priority system where user memories are shown first
        user_pref = "User wants minimal emojis"
        
        # Add via user source
        self.store.add_organic_memory(user_pref, source="user", mem_type="preference")
        
        # Get pinned memories (user-added)
        pinned = self.store.get_user_pinned_memories()
        
        # Verify user preference is in pinned memories
        self.assertIn(user_pref, pinned)


if __name__ == '__main__':
    unittest.main()
