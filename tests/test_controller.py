
import pytest
from unittest.mock import MagicMock
from app.processors import ControlDecision

@pytest.fixture
def controller():
    llm = MagicMock()
    return ControlDecision(llm)

def test_validate_decision_valid(controller):
    packet = {}
    valid_decision = {
        "next_node": "synthesize",
        "execution_mode": "PROPOSE",
        "approval_required": True,
        "questions": []
    }
    assert controller._validate_decision(valid_decision, packet) == True

def test_validate_decision_execute_questions(controller):
    packet = {}
    invalid_decision = {
        "next_node": "generate",
        "execution_mode": "EXECUTE",
        "approval_required": False,
        "questions": ["Why?"] # EXECUTE blocking questions
    }
    assert controller._validate_decision(invalid_decision, packet) == False

def test_validate_decision_approval_guard(controller):
    packet = {}
    invalid_decision = {
        "next_node": "generate", # Blocked
        "execution_mode": "PROPOSE",
        "approval_required": True
    }
    assert controller._validate_decision(invalid_decision, packet) == False

def test_fallback_structure(controller):
    packet = {"execution_mode": "EXECUTE"}
    fb = controller._fallback_decision(packet, "reason")
    assert fb["next_node"] == "build_prompt"  # Now routes to build_prompt for response generation
    assert fb["approval_required"] == False  # No approval needed for fallback response
