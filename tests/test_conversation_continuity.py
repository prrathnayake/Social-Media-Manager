"""
Test Conversation Continuity
Covers: multi-turn conversations, session restarts, and organic memory persistence.
"""
import unittest
import tempfile
import os
import shutil
import uuid
from memory.core import MemoryStore
from app.db import get_project_db


class TestConversationContinuity(unittest.TestCase):
    """Test suite for conversation continuity and memory persistence"""
    
    def setUp(self):
        """Create temporary project directory and initialize memory"""
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "project.sqlite3")
        self.store = MemoryStore(self.db_path)
        self.conversation_id = str(uuid.uuid4())
        
    def tearDown(self):
        """Clean up temporary directory"""
        try:
            shutil.rmtree(self.test_dir, ignore_errors=True)
        except OSError:
            pass
    
    def test_multi_turn_conversation(self):
        """Test that conversation history is maintained across multiple turns"""
        # Simulate a multi-turn conversation
        self.store.add_message(self.conversation_id, "user", "I want to create a campaign")
        self.store.add_message(self.conversation_id, "assistant", "Great! What platform?")
        self.store.add_message(self.conversation_id, "user", "Twitter and Instagram")
        self.store.add_message(self.conversation_id, "assistant", "Got it. What's the topic?")
        
        # Retrieve recent messages
        recent = self.store.get_recent(self.conversation_id, limit=4)
        
        # Verify all turns are preserved
        self.assertEqual(len(recent), 4)
        self.assertEqual(recent[0][0], "user")
        self.assertEqual(recent[0][1], "I want to create a campaign")
        self.assertEqual(recent[3][0], "assistant")
        self.assertIn("topic", recent[3][1])
    
    def test_session_restart_with_new_conversation(self):
        """Test that starting a new conversation (/new) creates separate thread"""
        conversation_id_1 = str(uuid.uuid4())
        conversation_id_2 = str(uuid.uuid4())
        
        # First conversation
        self.store.add_message(conversation_id_1, "user", "Create a post about AI")
        self.store.add_message(conversation_id_1, "assistant", "Here's your AI post")
        
        # Second conversation (simulating /new)
        self.store.add_message(conversation_id_2, "user", "Create a post about cooking")
        self.store.add_message(conversation_id_2, "assistant", "Here's your cooking post")
        
        # Verify conversations are separate
        recent_1 = self.store.get_recent(conversation_id_1, limit=10)
        recent_2 = self.store.get_recent(conversation_id_2, limit=10)
        
        self.assertEqual(len(recent_1), 2)
        self.assertEqual(len(recent_2), 2)
        self.assertIn("AI", recent_1[0][1])
        self.assertIn("cooking", recent_2[0][1])
    
    def test_organic_memory_persists_across_sessions(self):
        """Test that organic memories persist even after starting new conversation"""
        # Add organic memory in first session
        self.store.add_organic_memory("User prefers casual tone", source="agent")
        
        # Start new conversation (simulate /new)
        new_conversation_id = str(uuid.uuid4())
        
        # Organic memories should still be available
        memories = self.store.get_all_memories()
        
        self.assertIn("User prefers casual tone", memories)
        self.assertEqual(len(memories), 1)
    
    def test_summary_generation_maintains_context(self):
        """Test that conversation summaries preserve important context"""
        # Add many messages to trigger summary
        for i in range(10):
            self.store.add_message(self.conversation_id, "user", f"Question {i}")
            self.store.add_message(self.conversation_id, "assistant", f"Answer {i}")
        
        # Set a summary
        summary = "User is planning a social media campaign for product launch. Prefers Twitter and Instagram."
        self.store.set_summary(self.conversation_id, summary)
        
        # Retrieve summary
        retrieved = self.store.get_summary(self.conversation_id)
        
        self.assertEqual(retrieved, summary)
        self.assertIn("Twitter", retrieved)
        self.assertIn("Instagram", retrieved)
    
    def test_full_conversation_text_retrieval(self):
        """Test retrieving full conversation text for summarization"""
        # Add several messages
        self.store.add_message(self.conversation_id, "user", "Hello")
        self.store.add_message(self.conversation_id, "assistant", "Hi there!")
        self.store.add_message(self.conversation_id, "user", "Create a post")
        self.store.add_message(self.conversation_id, "assistant", "Sure thing")
        
        # Get full text
        full_text = self.store.get_full_text(self.conversation_id)
        
        # Verify all messages are included
        self.assertIn("Hello", full_text)
        self.assertIn("Hi there!", full_text)
        self.assertIn("Create a post", full_text)
        self.assertIn("Sure thing", full_text)


if __name__ == '__main__':
    unittest.main()
