import unittest
from unittest.mock import MagicMock, patch
from app.processors import MemoryRater

class TestMemoryGates(unittest.TestCase):
    def setUp(self):
        self.mock_llm = MagicMock()
        self.mock_llms = MagicMock()
        self.mock_llms.t0 = self.mock_llm
        self.rater = MemoryRater(self.mock_llms)
        self.GATES_ALLOWED = self.rater.COMMON_KEYS.copy()
        self.GATES_ALLOWED.add("color_direction")
        self.GATES_ALLOWED.add("brand_name")

    def test_gate_rejects_decisions(self):
        """Should reject 'User chose option A'."""
        candidate = {
            "key": "color_direction", # Valid Key
            "value": "User chose option A for the timeline", # Invalid Value
            "confidence": 0.9,
            "source_quote": "option A"
        }
        user_text = "I think I will go with option A."
        
        self.assertFalse(
            self.rater._validate_candidate(candidate, user_text, self.GATES_ALLOWED),
            "Gate failed to reject blocked pattern 'option'"
        )

    def test_gate_rejects_invalid_keys(self):
        """Should reject keys not in ALLOWED_KEYS."""
        candidate = {
            "key": "random_thought", # Invalid Key
            "value": "I like turtles",
            "confidence": 0.9,
            "source_quote": "I like turtles"
        }
        user_text = "I like turtles"
        
        self.assertFalse(
            self.rater._validate_candidate(candidate, user_text, self.GATES_ALLOWED),
            "Gate failed to reject invalid key"
        )

    def test_gate_rejects_low_confidence(self):
        """Should reject confidence < 0.75."""
        candidate = {
            "key": "brand_name",
            "value": "Maybe Nike?",
            "confidence": 0.5, # Low
            "source_quote": "Maybe Nike"
        }
        user_text = "Maybe Nike"
        
        self.assertFalse(
            self.rater._validate_candidate(candidate, user_text, self.GATES_ALLOWED),
            "Gate failed to reject low confidence"
        )

    def test_gate_accepts_valid_preference(self):
        """Should accept valid, high-confidence preference."""
        candidate = {
            "key": "color_direction",
            "value": "Neon cyan and black",
            "confidence": 0.95,
            "source_quote": "neon cyan and black"
        }
        user_text = "I really want a neon cyan and black aesthetic."
        
        self.assertTrue(
            self.rater._validate_candidate(candidate, user_text, self.GATES_ALLOWED),
            "Gate valid rejection valid preference"
        )

    def test_gate_rejects_hallucinated_quote(self):
        """Should reject if source_quote is not in text."""
        candidate = {
            "key": "brand_name",
            "value": "Acme Corp",
            "confidence": 0.9,
            "source_quote": "Acme Corp"
        }
        # Text does NOT contain "Acme Corp"
        user_text = "I don't have a name yet."
        
        self.assertFalse(
            self.rater._validate_candidate(candidate, user_text, self.GATES_ALLOWED),
            "Gate failed to reject hallucinated quote"
        )

if __name__ == "__main__":
    unittest.main()
