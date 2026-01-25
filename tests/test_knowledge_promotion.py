"""
Test Knowledge Promotion (Phase 6)
Verifies that MemoryRater correctly identifies and promotes RAG knowledge.
"""
import unittest
from unittest.mock import MagicMock, patch, AsyncMock
from langchain_core.messages import AIMessage
from app.processors import MemoryRater
import json

class TestKnowledgePromotion(unittest.IsolatedAsyncioTestCase):
    
    def setUp(self):
        self.mock_llms = MagicMock()
        # MemoryRater uses llms.t0
        self.rater = MemoryRater(self.mock_llms)
        # Convenience alias. run_llm uses select_model(llms) which returns mock_llms.t0
        self.mock_llm_container = self.mock_llms.t0
        # But run_llm accesses .llm attribute
        self.mock_llm = self.mock_llm_container.llm
        
    async def test_rater_promotes_rag_knowledge(self):
        """Verify rater extracts info from RAG context with source='rag'"""
        conversation = "User: config for encryption?\nAssistant: Use ENCRYPTION_KEY."
        rag_context = "PROJECT KNOWLEDGE: The system uses AES-128 Fernet encryption controlled by the ENCRYPTION_KEY env var."
        
        # Mock LLM Response
        mock_response = {
            "memories": [
                {
                    "content": "System uses AES-128 Fernet encryption",
                    "type": "fact",
                    "source": "rag",
                    "importance": 5,
                    "expires_in_days": None
                }
            ]
        }
        # run_llm uses await executable.ainvoke(...)
        self.mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content=json.dumps(mock_response)))
        
        # Run
        result = await self.rater.run(conversation, rag_context)
        
        # Assertions - MemoryRater.run() returns {'new': [...], 'conflicts': [...]}
        new_memories = result.get('new', [])
        self.assertEqual(len(new_memories), 1)
        self.assertEqual(new_memories[0]['source'], 'rag')
        self.assertEqual(new_memories[0]['content'], "System uses AES-128 Fernet encryption")
        
        # Verify Prompt Construction
        args, _ = self.mock_llm.ainvoke.call_args
        messages = args[0]
        # Check system message (index 0) contains RAG context header
        self.assertIn("Project Context (RAG)", messages[0].content)
        self.assertIn(rag_context, messages[0].content)

    async def test_rater_ignores_empty_rag(self):
        """Verify prompt doesn't include RAG section if empty"""
        conversation = "User: Hi"
        
        self.mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content='{"memories": []}'))
        
        await self.rater.run(conversation, "")
        
        args, _ = self.mock_llm.ainvoke.call_args
        messages = args[0]
        # Verify fallback text is present
        self.assertIn("No project context available.", messages[0].content)

if __name__ == '__main__':
    unittest.main()
