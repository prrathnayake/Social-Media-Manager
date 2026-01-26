"""
Verification tests for router hardening rules in control_decision_node.
"""
import unittest
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
from app.graph import State

class TestRouterHardening(unittest.IsolatedAsyncioTestCase):
    
    @patch("app.events.emit")
    async def test_intent_confirmed_override(self, mock_emit):
        """Verify that intent_confirmed=True forces build_prompt route."""
        from app.graph import control_decision_node
        
        state = {
            "user_input": "any message",
            "intent_confirmed": True,
            "execution_mode": "COLLECTING",
            "messages": []
        }
        
        new_state = await control_decision_node(state)
        
        self.assertEqual(new_state["route"], "build_prompt")
        self.assertEqual(new_state["execution_mode"], "EXECUTE")
        self.assertFalse(new_state.get("approval_required"))

    @patch("app.graph._controller")
    @patch("app.graph.build_decision_packet")
    @patch("app.events.emit")
    async def test_approval_required_hard_block(self, mock_emit, mock_packet, mock_controller):
        """Verify that approval_required=True blocks execution nodes."""
        from app.graph import control_decision_node
        from app.graph import _controller
        
        # Ensure _controller is patched/set
        mock_controller.run = AsyncMock(return_value={
            "next_node": "build_prompt", 
            "execution_mode": "EXECUTE",
            "approval_required": True,
            "awaiting_user": True,
            "_meta": {"validation": "pass"}
        })
        
        # We need to manually inject the mock into the module since we are patching it
        with patch("app.graph._controller", mock_controller):
            state = {
                "user_input": "I would like you to proceed with generating the assets now please.",
                "messages": [],
                "approval_required": True,
                "intent_confirmed": False
            }
            
            new_state = await control_decision_node(state)
            
            # Should be blocked and redirected to store_answer
            self.assertEqual(new_state["route"], "store_answer")
            self.assertTrue(new_state["approval_required"])

if __name__ == "__main__":
    unittest.main()
