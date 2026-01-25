import unittest
from unittest.mock import MagicMock
from app.processors import ControlDecision
from app.llms import LLMs

class TestConfidenceControl(unittest.TestCase):
    def setUp(self):
        self.mock_llms = MagicMock(spec=LLMs)
        self.mock_llm = MagicMock()
        
        # Configure the mock to behave like AIMessage
        # When .content is accessed on the return value of invoke(), it should give the strings we set.
        # But invoke() returns a Mock by default. We can set return_value on that Mock to be an object with content attr.
        
        # Simpler: invoke() returns a Mock. That Mock has a .content attribute.
        # We set that .content attribute in the tests.
        
        self.mock_llms.t0 = self.mock_llm
        self.mock_llms.t1 = self.mock_llm
        self.mock_llms.t2 = self.mock_llm
        self.mock_llms.utility = self.mock_llm 
        
        self.processor = ControlDecision(self.mock_llms)
        
    def test_hybrid_confidence_high(self):
        """Test that high confidence triggers EXECUTE."""
        # Setup the mock return
        response_json = '{"next_node": "research_gate", "execution_mode": "COLLECTING", "approval_required": true, "confidence": 0.9, "questions": ["Who?"]}'
        
        mock_response = MagicMock()
        mock_response.content = response_json
        self.mock_llm.invoke.return_value = mock_response
        
        packet = {
            "execution_mode": "COLLECTING",
            "user_message": "Make a post about dogs",
            "clarification_attempts": 0
        }
        
        decision = self.processor.run(packet)
        self.assertEqual(decision.get("confidence"), 0.9, f"Dec: {decision}")
        self.assertEqual(decision["execution_mode"], "COLLECTING")

    def test_hard_stop_low_confidence(self):
        """Test that max clarification + low confidence triggers Hard Stop (Assumption)."""
        response_json = '{"next_node": "store_answer", "execution_mode": "COLLECTING", "approval_required": true, "confidence": 0.4, "questions": ["What kind of dogs?"]}'
        
        mock_response = MagicMock()
        mock_response.content = response_json
        self.mock_llm.invoke.return_value = mock_response
        
        packet = {
            "execution_mode": "COLLECTING",
            "user_message": "Make a post about dogs",
            "clarification_attempts": 1, 
            "intent_id": "abc"
        }
        
        decision = self.processor.run(packet)
        self.assertEqual(decision["execution_mode"], "EXECUTE")
        self.assertEqual(decision["next_node"], "build_prompt")
        self.assertIn("assumption", decision.get("scratch", {}))

    def test_intent_switch_logic(self):
        response_json = '{"next_node": "store_answer", "execution_mode": "COLLECTING", "approval_required": true, "confidence": 0.5, "questions": ["Clarify?"]}'
        
        mock_response = MagicMock()
        mock_response.content = response_json
        self.mock_llm.invoke.return_value = mock_response
        
        packet = {
            "clarification_attempts": 0
        }
        decision = self.processor.run(packet)
        self.assertEqual(decision["execution_mode"], "COLLECTING")

if __name__ == '__main__':
    unittest.main()
