"""
Verification tests for Controller JSON robustness (balanced parsing & retries).
"""
import unittest
import asyncio
from unittest.mock import MagicMock, patch
from app.processors import ControlDecision
from langchain_core.messages import AIMessage

class TestControllerRobustness(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.llms = MagicMock()
        self.controller = ControlDecision(self.llms)

    def test_balanced_brace_parsing(self):
        """Verify that balanced-brace parser extracts clean JSON from messy text."""
        messy_json = "Some preamble { \"next_node\": \"test\" } followed by garbage { } and more"
        result = self.controller._parse_json(messy_json)
        self.assertEqual(result.get("next_node"), "test")

        # Nested JSON
        nested_json = "Text { \"a\": { \"b\": 1 } } final"
        result = self.controller._parse_json(nested_json)
        self.assertEqual(result.get("a", {}).get("b"), 1)

    @patch("app.processors.run_llm")
    async def test_retry_on_invalid_json(self, mock_run_llm):
        """Verify that ControlDecision retries when LLM returns invalid JSON."""
        # 1. Invalid JSON, 2. Valid JSON
        mock_run_llm.side_effect = [
            (AIMessage(content="Bad JSON { "), {}),
            (AIMessage(content="{ \"next_node\": \"build_prompt\", \"execution_mode\": \"EXECUTE\", \"approval_required\": false, \"awaiting_user\": false }"), {})
        ]
        
        packet = {"user_message": "test", "execution_mode": "COLLECTING"}
        result = await self.controller.run(packet)
        
        self.assertEqual(mock_run_llm.call_count, 2)
        self.assertEqual(result["next_node"], "build_prompt")

    @patch("app.processors.run_llm")
    async def test_strict_schema_filtering(self, mock_run_llm):
        """Verify that extra keys are filtered out."""
        mock_run_llm.return_value = (
            AIMessage(content="{ \"next_node\": \"build_prompt\", \"execution_mode\": \"EXECUTE\", \"approval_required\": false, \"awaiting_user\": false, \"malicious_key\": \"hack\" }"),
            {}
        )
        
        packet = {"user_message": "test"}
        result = await self.controller.run(packet)
        
        self.assertIn("next_node", result)
        self.assertNotIn("malicious_key", result)

if __name__ == "__main__":
    unittest.main()
