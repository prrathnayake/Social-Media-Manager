import unittest
from app.context import ContextAssembler, ContextPolicy

class TestContextAssembler(unittest.TestCase):

    def test_minimal_policy(self):
        """Test minimal policy excludes everything but basics."""
        state = {
            "messages": ["msg1", "msg2"],
            "summary": "This is a summary",
            "memories": {"foo": "bar"},
            "assets": ["img1"]
        }
        
        policy = ContextPolicy.minimal()
        ctx = ContextAssembler.build(state, policy)
        
        self.assertEqual(ctx["recent_messages"], [])
        self.assertEqual(ctx["summary"], "")
        # Should not have random keys injected
        self.assertTrue("memories" not in ctx)

    def test_standard_chat_policy(self):
        """Test standard chat policy includes history."""
        state = {
            "messages": ["msg1", "msg2", "msg3", "msg4", "msg5", "msg6"],
            "summary": "This is a summary",
        }
        
        policy = ContextPolicy.standard_chat()
        # include_recent_turns=5 by default
        ctx = ContextAssembler.build(state, policy)
        
        self.assertEqual(len(ctx["recent_messages"]), 5)
        self.assertEqual(ctx["recent_messages"][0], "msg2") # Last 5
        self.assertEqual(ctx["summary"], "This is a summary")

    def test_custom_policy(self):
        """Test explicit settings."""
        policy = ContextPolicy(
            include_chat_summary=False,
            include_recent_turns=1
        )
        state = {
            "messages": ["A", "B"],
            "summary": "summary"
        }
        ctx = ContextAssembler.build(state, policy)
        
        self.assertEqual(ctx["recent_messages"], ["B"])
        self.assertEqual(ctx["summary"], "")

if __name__ == '__main__':
    unittest.main()
