import unittest
from unittest.mock import MagicMock
from app.context import ContextAssembler, ContextPolicy
from app.graph import State 

class TestTraceAudit(unittest.TestCase):
    def setUp(self):
        # Setup rich state with "bloat"
        self.bloated_state = {
            "conversation_id": "test",
            "messages": ["a" for _ in range(50)], # Huge history
            "organic_memories": "Secret Memory 1\nSecret Memory 2",
            "retrieved_docs": "Internal Doc Content",
            "image_brief": {"style": "secret style"},
            "user_input": "Hello"
        }

    def test_controller_minimal_context(self):
        """Trace Audit: Controller call must NOT see organic memories or docs."""
        # Policy: Standard Chat (Summary + Recent only)
        # Assuming Controller uses Standard Chat policy
        policy = ContextPolicy.standard_chat() 
        policy.include_rag = False
        
        ctx = ContextAssembler.build(self.bloated_state, policy)
        
        # Assertions
        self.assertNotIn("organic_memories", ctx)
        self.assertNotIn("retrieved_docs", ctx)
        self.assertIn("recent_messages", ctx)
        self.assertLess(len(ctx["recent_messages"]), 10) # Truncated

    def test_research_gate_minimal(self):
        """Trace Audit: Research Gate must see only input + explicit context."""
        policy = ContextPolicy.minimal()
        ctx = ContextAssembler.build(self.bloated_state, policy)
        
        # Should have empty collections, not full state data
        self.assertEqual(ctx.get("recent_messages"), [])
        self.assertEqual(ctx.get("summary"), "")

    def test_asset_exclusion(self):
        """Trace Audit: Assets shouldn't leak unless policy allows."""
        policy = ContextPolicy.standard_chat()
        # Ensure include_assets is False by default
        self.assertFalse(policy.include_assets)
        
        ctx = ContextAssembler.build(self.bloated_state, policy)
        self.assertNotIn("image_brief", ctx)

if __name__ == '__main__':
    unittest.main()
