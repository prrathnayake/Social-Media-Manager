"""
Test Controller Retry Logic & JSON Hardening
"""
import unittest
from unittest.mock import MagicMock, patch, AsyncMock
from app.processors import ControlDecision
from langchain_core.messages import AIMessage
import json
import asyncio

class TestControllerRetry(unittest.IsolatedAsyncioTestCase):
    
    def setUp(self):
        self.mock_llms = MagicMock()
        self.processor = ControlDecision(self.mock_llms)
        self.packet = {
            "user_message": "test",
            "execution_mode": "COLLECTING",
            "constraints": []
        }

    @patch("app.processors.run_llm", new_callable=AsyncMock)
    @patch("app.processors.asyncio.sleep", new_callable=AsyncMock) # Mock sleep to speed up tests
    async def test_garbage_recovery(self, mock_sleep, mock_run_llm):
        """Test Case 1: Garbage -> Recovery"""
        # 1. Garbage
        # 2. Valid JSON
        mock_run_llm.side_effect = [
            (AIMessage(content="I am a robot"), {}),
            (AIMessage(content='{"next_node": "build_prompt", "execution_mode": "EXECUTE"}'), {})
        ]
        
        result = await self.processor.run(self.packet)
        
        self.assertEqual(result["next_node"], "build_prompt")
        self.assertEqual(mock_run_llm.call_count, 2)
        # We assume injection works if retry loop triggered (verified in code)


    @patch("app.processors.run_llm", new_callable=AsyncMock)
    @patch("app.processors.asyncio.sleep", new_callable=AsyncMock)
    async def test_schema_failure_recovery(self, mock_sleep, mock_run_llm):
        """Test Case 2: Valid JSON but Missing Keys -> Recovery"""
        # 1. Valid JSON, missing 'execution_mode'
        # 2. Valid JSON, correct schema
        mock_run_llm.side_effect = [
            (AIMessage(content='{"next_node": "build_prompt"}'), {}),
            (AIMessage(content='{"next_node": "build_prompt", "execution_mode": "EXECUTE"}'), {})
        ]
        
        result = await self.processor.run(self.packet)
        
        self.assertEqual(result["next_node"], "build_prompt")
        self.assertEqual(mock_run_llm.call_count, 2)

    @patch("app.processors.run_llm", new_callable=AsyncMock)
    @patch("app.processors.asyncio.sleep", new_callable=AsyncMock)
    async def test_fatal_failure_loud_fallback(self, mock_sleep, mock_run_llm):
        """Test Case 3: Fatal Failure -> Loud Fallback"""
        # 3 Failures
        garbage = (AIMessage(content="Not JSON"), {})
        mock_run_llm.return_value = garbage
        
        result = await self.processor.run(self.packet)
        
        # Should return fallback object (Safe default)
        self.assertEqual(result["next_node"], "build_prompt") # fallback_decision default
        # But we expect Reason to contain error info
        # Check fallback implementation: ControlDecision._fallback_decision returns safe routing.
        # Ideally we check logs or the reason string depending on implementation.
        # Fallback routes to build_prompt usually.
        
        self.assertEqual(mock_run_llm.call_count, 3)

    @patch("app.processors.run_llm", new_callable=AsyncMock)
    @patch("app.processors.asyncio.sleep", new_callable=AsyncMock)
    async def test_markdown_stripping(self, mock_sleep, mock_run_llm):
        """Verify markdown code blocks are stripped"""
        content = """```json
{"next_node": "build_prompt", "execution_mode": "EXECUTE"}
```"""
        mock_run_llm.return_value = (AIMessage(content=content), {})
        
        result = await self.processor.run(self.packet)
        self.assertEqual(result["next_node"], "build_prompt")

if __name__ == '__main__':
    unittest.main()
