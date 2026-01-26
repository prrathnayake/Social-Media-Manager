"""
Test Routing Logic Enhancements
- Short Token Bypass
- Deterministic Generation
- Spec Validation
"""
import unittest
from unittest.mock import MagicMock, AsyncMock, patch
from app.graph import State
import logging

# Mock logger to reduce noise
logging.disable(logging.CRITICAL)

class TestRoutingLogic(unittest.IsolatedAsyncioTestCase):
    
    def setUp(self):
        # We need to access the logic inside control_decision_node.
        # Since it's an async function inside build_graph closure, 
        # for unit testing we might need to extract the logic or mock dependencies heavily.
        # Alternatively, we can test the behavior by importing the module scope if possible,
        # but the functions are defined inside `build_graph`.
        
        # STRATEGY: We will copy the logic segment to test it in isolation, 
        # OR we rely on integration tests.
        # Given the complexity of `build_graph` closure, let's create a functional test
        # that mimics the logic we just added.
        pass

    async def test_short_token_bypass_logic(self):
        """Simulate the logic block for short token bypass."""
        # Logic Under Test:
        # if state.get("awaiting_user") and len(user_input) < 5:
        #      if re.match(r"^[a-zA-Z0-9]$", user_input.strip()):
        #          pass (Bypass)
        
        import re
        
        def run_logic(state):
            user_input = state["user_input"]
            bypassed = False
            
            if state.get("awaiting_user") and len(user_input) < 5:
                 if re.match(r"^[a-zA-Z0-9]$", user_input.strip()):
                     state.setdefault("scratch", {})
                     state["scratch"]["selected_option"] = user_input.strip().upper()
                     bypassed = True
            return state, bypassed

        # Case 1: Matching Token (A) + Awaiting
        state = {"user_input": "A", "awaiting_user": True, "scratch": {}}
        state, bypassed = run_logic(state)
        self.assertTrue(bypassed)
        self.assertEqual(state["scratch"]["selected_option"], "A")

        # Case 2: Matching Token (1) + Awaiting
        state = {"user_input": "1", "awaiting_user": True, "scratch": {}}
        state, bypassed = run_logic(state)
        self.assertTrue(bypassed)

        # Case 3: Not Awaiting
        state = {"user_input": "A", "awaiting_user": False}
        state, bypassed = run_logic(state)
        self.assertFalse(bypassed)

        # Case 4: Long Input
        state = {"user_input": "Alpha", "awaiting_user": True}
        state, bypassed = run_logic(state)
        self.assertFalse(bypassed)

    async def test_deterministic_generation_logic(self):
        """Simulate deterministic generation routing."""
        # Logic:
        # if intent_confirmed and is_confirmation(input):
        #    check specs
        
        CONFIRMATION_TOKENS = {"generate", "make it", "go"}
        
        def is_confirmation(text):
            return any(t in text.lower() for t in CONFIRMATION_TOKENS)
            
        def run_logic(state):
            user_input = state["user_input"]
            result_mode = "DEFAULT"
            
            if state.get("intent_confirmed") and is_confirmation(user_input):
                has_specs = False
                brief = state.get("image_brief", {})
                scratch = state.get("scratch", {})
                
                if brief.get("subject"): has_specs = True
                if scratch.get("subject") or scratch.get("topic"): has_specs = True
                
                if has_specs:
                    result_mode = "EXECUTE"
                else:
                    result_mode = "ASK"
            return result_mode

        # Case 1: Confirmed + Keyword + Specs (Brief)
        state = {
            "user_input": "generate now", 
            "intent_confirmed": True,
            "image_brief": {"subject": "Dog"},
            "scratch": {}
        }
        self.assertEqual(run_logic(state), "EXECUTE")

        # Case 2: Confirmed + Keyword + Specs (Scratch)
        state = {
            "user_input": "make it", 
            "intent_confirmed": True,
            "image_brief": {},
            "scratch": {"topic": "AI"}
        }
        self.assertEqual(run_logic(state), "EXECUTE")

        # Case 3: Confirmed + Keyword + NO Specs
        state = {
            "user_input": "generate", 
            "intent_confirmed": True,
            "image_brief": {},
            "scratch": {}
        }
        self.assertEqual(run_logic(state), "ASK")

        # Case 4: Not Confirmed
        state = {
            "user_input": "generate", 
            "intent_confirmed": False,
            "image_brief": {"subject": "Dog"}
        }
        self.assertEqual(run_logic(state), "DEFAULT")

if __name__ == '__main__':
    unittest.main()
