import pytest
from unittest.mock import MagicMock, AsyncMock
from app.graph import router

class TestWorkflow:
    
    def test_router_forces_execute_pipeline(self):
        """Verify that EXECUTE mode forces build_prompt even if target is wrong."""
        state = {
            "execution_mode": "EXECUTE",
            "route": "research_gate", # Wrong target for EXECUTE
            "skip_nodes": []
        }
        
        # Should override research_gate to build_prompt
        next_node = router(state)
        assert next_node == "build_prompt"
        
    def test_router_latch_forces_execute(self):
        """Verify that intent_confirmed flag forces build_prompt."""
        state = {
            "execution_mode": "COLLECTING", # Mode not flipped yet
            "intent_confirmed": True, # But intent is confirmed
            "route": "store_answer"
        }
        
        next_node = router(state)
        assert next_node == "build_prompt"

    def test_router_skip_fallbacks(self):
        """Verify skip_nodes fallbacks."""
        # 1. Skip Research -> Inspiration
        state = {
            "execution_mode": "COLLECTING",
            "route": "research_gate",
            "skip_nodes": ["research_gate"]
        }
        assert router(state) == "inspiration_gate"
        
        # 2. Skip Inspiration -> Control
        state = {
            "execution_mode": "COLLECTING",
            "route": "inspiration_gate",
            "skip_nodes": ["inspiration_gate"]
        }
        assert router(state) == "control_decision"

    @pytest.mark.asyncio
    async def test_control_decision_logic(self):
        """Test the logic we added to ControlDecision (unit test approach)."""
        from app.processors import ControlDecision
        from unittest.mock import patch, MagicMock, AsyncMock
        
        # Mock LLMs dependency
        llms = MagicMock()
        cd = ControlDecision(llms)
        
        # 1. Confirm Override
        # We patch app.processors.run_llm because ControlDecision calls it
        mock_resp = MagicMock()
        mock_resp.content = '{"execution_mode": "EXECUTE", "intent_confirmed": true}'
        
        with patch("app.processors.run_llm", new_callable=AsyncMock) as mock_run_llm:
            mock_run_llm.return_value = (mock_resp, {})
            
            packet = {"user_message": "Yes, confirm it now."}
            res = await cd.run(packet)
            
            # Since "Yes, confirm it now" triggers a REGEX OVERRIDE in ControlDecision.run (Line 285),
            # it might NOT call run_llm at all.
            # If it uses regex, it returns deterministic dict.
            # Let's verify expectations:
            assert res["execution_mode"] == "EXECUTE"
            assert res["intent_confirmed"] is True
            
            # 2. Stop Override
            # Also regex triggered
            packet = {"user_message": "Wait, stop."}
            res = await cd.run(packet)
            assert res["execution_mode"] == "COLLECTING"
            assert res.get("intent_confirmed", False) is False
            
            # 3. Traffic Light Force Green
            # Also logic check
            packet = {"execution_mode": "EXECUTE", "user_message": "..."}
            res = await cd.run(packet)
            # Should strictly return build_prompt without calling LLM
            assert res["next_node"] == "build_prompt"
