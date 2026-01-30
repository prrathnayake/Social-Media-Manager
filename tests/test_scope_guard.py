import unittest
from unittest.mock import MagicMock, patch, AsyncMock
from langchain_core.messages import AIMessage
from app.scope import ScopeGuardian, Scope

class TestScopeGuardian(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.mock_llm = MagicMock()
        # Mock run_llm inside ScopeGuardian.classify? 
        # ScopeGuardian calls run_llm which is imported. We need to patch run_llm.
        # But wait, ScopeGuardian takes llms in init but uses run_llm from module?
        # Looking at app/scope.py: 
        #   from app.llm_controller import run_llm
        #   resp_msg, _ = await run_llm(...)
        # So we must patch app.scope.run_llm.
        self.guardian = ScopeGuardian(self.mock_llm)

    async def test_social_media_classification(self):
        """Test strict social media logic."""
        # Mock response tuple (message, meta)
        mock_msg = AIMessage(content='''
        {
            "scope": "ALLOW",
            "reasoning": "User asked for a tweet.",
            "suggested_redirect": null
        }
        ''')
        
        with patch('app.scope.run_llm', new_callable=AsyncMock) as mock_run:
            mock_run.return_value = (mock_msg, {})
            
            result = await self.guardian.classify("Write a tweet about AI")
            self.assertEqual(result["scope"], "SOCIAL_MEDIA_RELATED")
        
    async def test_out_of_scope_classification(self):
        """Test out of scope logic."""
        mock_msg = AIMessage(content='''
        ```json
        {
            "scope": "BLOCK",
            "reasoning": "User asked about quantum physics.",
            "suggested_redirect": "Write a post about science?"
        }
        ```
        ''')
        
        with patch('app.scope.run_llm', new_callable=AsyncMock) as mock_run:
            mock_run.return_value = (mock_msg, {})
            
            result = await self.guardian.classify("Explain quantum physics")
            self.assertEqual(result["scope"], "OUT_OF_SCOPE")
            self.assertEqual(result["suggested_redirect"], "Write a post about science?")

    async def test_json_parsing_resilience(self):
        """Test handling of poorly formatted JSON."""
        # Mock failure response
        mock_msg = AIMessage(content='I am not outputting JSON')
        
        with patch('app.scope.run_llm', new_callable=AsyncMock) as mock_run:
            mock_run.return_value = (mock_msg, {})
            
            result = await self.guardian.classify("Bad input")
            # Should fail safe to SOCIAL_MEDIA_RELATED per implementation (Fail Open)
            self.assertEqual(result["scope"], "SOCIAL_MEDIA_RELATED")
            self.assertIn("Override", result["reasoning"])

if __name__ == '__main__':
    unittest.main()
