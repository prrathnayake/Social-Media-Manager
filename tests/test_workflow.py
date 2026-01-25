import unittest
from unittest.mock import MagicMock
from app.graph import router

class TestWorkflow(unittest.TestCase):
    
    def test_router_forces_execute_pipeline(self):
        """Verify that EXECUTE mode forces build_prompt even if target is wrong."""
        state = {
            "execution_mode": "EXECUTE",
            "route": "research_gate", # Wrong target for EXECUTE
            "skip_nodes": []
        }
        
        # Should override research_gate to build_prompt
        next_node = router(state)
        self.assertEqual(next_node, "build_prompt")
        
    def test_router_latch_forces_execute(self):
        """Verify that intent_confirmed flag forces build_prompt."""
        state = {
            "execution_mode": "COLLECTING", # Mode not flipped yet
            "intent_confirmed": True, # But intent is confirmed
            "route": "store_answer"
        }
        
        next_node = router(state)
        self.assertEqual(next_node, "build_prompt")

    def test_router_skip_fallbacks(self):
        """Verify skip_nodes fallbacks."""
        # 1. Skip Research -> Inspiration
        state = {
            "execution_mode": "COLLECTING",
            "route": "research_gate",
            "skip_nodes": ["research_gate"]
        }
        self.assertEqual(router(state), "inspiration_gate")
        
        # 2. Skip Inspiration -> Control
        state = {
            "execution_mode": "COLLECTING",
            "route": "inspiration_gate",
            "skip_nodes": ["inspiration_gate"]
        }
        self.assertEqual(router(state), "control_decision")

    def test_control_decision_logic(self):
        """Test the logic we added to ControlDecision (unit test approach)."""
        from app.processors import ControlDecision
        
        # Mock LLMs
        llms = MagicMock()
        cd = ControlDecision(llms)
        
        # 1. Confirm Override
        packet = {"user_message": "Yes, confirm it now."}
        res = cd.run(packet)
        self.assertEqual(res["execution_mode"], "EXECUTE")
        self.assertTrue(res["intent_confirmed"])
        
        # 2. Stop Override
        packet = {"user_message": "Wait, stop."}
        res = cd.run(packet)
        self.assertEqual(res["execution_mode"], "COLLECTING")
        self.assertFalse(res.get("intent_confirmed", False))
        
        # 3. Traffic Light Force Green
        packet = {"execution_mode": "EXECUTE", "user_message": "..."}
        res = cd.run(packet)
        # Should strictly return build_prompt without calling LLM
        self.assertEqual(res["next_node"], "build_prompt")

if __name__ == "__main__":
    unittest.main()
