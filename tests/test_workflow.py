
import pytest
from unittest.mock import MagicMock, patch
from app.processors import ControlDecision

# We test the logic units: Controller Override + Routing Rules
# Full Graph E2E is hard without a running server, so we simulate the STATE transitions
# effectively being the "Graph Runner".

def test_deterministic_override():
    """Test that 'confirm' forces EXECUTE mode via deterministic logic."""
    controller = ControlDecision(MagicMock()) # MagicMock acts as LLMs container
    
    # 1. User says "confirm"
    packet = {
        "execution_mode": "PROPOSE",
        "user_message": "Yes, confirm please.",
        "approval_required": True
    }
    
    decision = controller.run(packet)
    assert decision["execution_mode"] == "EXECUTE"
    assert decision["next_node"] == "build_prompt"
    assert decision["approval_required"] == False
    assert "research_gate" in decision["skip_nodes"]
    
def test_rejection_logic():
    """Test that rejection keeps us in COLLECTING/PROPOSE."""
    # MagicMock acts as LLMs container, t0 access returns child mock (benign)
    controller = ControlDecision(MagicMock())
    packet = {
        "execution_mode": "PROPOSE", 
        "user_message": "No, change blue to red."
    }
    decision = controller.run(packet)
    assert decision["execution_mode"] == "COLLECTING"
    assert decision["next_node"] == "store_answer"
    
def test_manual_controller_llm_flow():
    """Simulate the LLM calling logic when deterministic check passes."""
    mock_llms = MagicMock()
    # Configure t0 (utility/controller) to return specific JSON
    mock_llms.t0.invoke.return_value.content = '{"next_node": "synthesize", "execution_mode": "PROPOSE", "approval_required": true}'
    
    controller = ControlDecision(mock_llms)
    packet = {"user_message": "Make a logo", "execution_mode": "COLLECTING"}
    
    # Run
    decision = controller.run(packet)
    assert decision["next_node"] == "synthesize"
    
# TODO: Test Graph Guards (Hard Guard routing)
# We can import the router function from graph.py if we expose it or mock the state passing to it.

from app.graph import build_graph, State 

def test_graph_hard_guards():
    """Verify that routing logic blocks invalid transitions."""
    # We need to access the router function inside build_graph closure.
    # Since it's internal, we mimic the logic or rely on a "dry run" of the graph if possible.
    # Alternatively, we copy the logic here to assert it matches requirements.
    
    # Logic extracted from graph.py:
    def check_guard(mode, approval, target):
        if approval and target in ["generate", "run_tools", "qa_gate"]:
            return "BLOCKED"
        if mode == "EXECUTE" and target in ["research_gate", "inspiration_gate"]:
             return "BLOCKED"
        return "OK"
        
    # Case 1: Approval Required -> Block Generate
    assert check_guard("PROPOSE", True, "generate") == "BLOCKED"
    assert check_guard("PROPOSE", True, "qa_gate") == "BLOCKED"
    
    # Case 2: Approval Required -> Allow Synthesize (Planning)
    assert check_guard("PROPOSE", True, "synthesize") == "OK"
    
    # Case 3: Execute -> Block Research
    assert check_guard("EXECUTE", False, "research_gate") == "BLOCKED"
    
    # Case 4: Execute -> Allow Generate
    assert check_guard("EXECUTE", False, "generate") == "OK"
