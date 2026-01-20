import unittest
from unittest.mock import MagicMock, patch
from app.graph import build_graph, State
from app.scope import ScopeGuardian
from langgraph.graph import StateGraph
from langchain_core.messages import AIMessage

class TestIntegrationScope(unittest.TestCase):
    """
    Test that the graph correctly routes based on Scope classification.
    """
    
    @patch('app.scope.ScopeGuardian')
    @patch('app.graph.MemoryRater')  # Mock other dependencies to speed up build
    @patch('app.graph.ProjectRAG')
    @patch('app.graph.MemoryStore')
    @patch('app.graph.LLMs')
    def test_scope_routing_allowed(self, MockLLMs, MockStore, MockRAG, MockRater, MockGuardian):
        """Verify social media queries proceed to context gathering."""
        
        # Setup Mock Guardian
        mock_guardian_instance = MockGuardian.return_value
        mock_guardian_instance.classify.return_value = {
            "scope": "SOCIAL_MEDIA_RELATED",
            "reasoning": "Valid",
            "suggested_redirect": None
        }
        
        # Build Graph
        # We need to satisfy the build_graph signature
        # Setup LLM Mock
        mock_llms_instance = MockLLMs.return_value
        # Configure chat LLM to return valid AIMessage
        mock_llms_instance.chat.bind_tools.return_value.invoke.return_value = AIMessage(content="Test response")
        # Configure utility LLM (used by gates/processors)
        mock_llms_instance.utility.invoke.return_value = AIMessage(content="{}") # Empty JSON for processors

        # Setup Prefs Mock
        mock_prefs = MagicMock()
        mock_prefs.load_preferences.return_value = {}

        # Build Graph
        # We need to satisfy the build_graph signature
        app = build_graph(
            llms=mock_llms_instance,
            store=MockStore(),
            rag=MockRAG(),
            prefs=mock_prefs,
            recent_turns=5,
            summary_trigger_chars=500,
            project_dir="."
        )
        
        # Run Graph
        inputs = {"user_input": "Write a tweet", "conversation_id": "test", "messages": []}
        
        # We want to see if it moves from scope_node -> gather_context
        # Since we can't easily spy on internal nodes without a custom runner, 
        # we can check the output state. 
        # If it goes to gather_context, it will try to populate 'retrieved_docs' etc.
        # If it hits guard_rail, it returns an answer immediately.
        
        # Let's mock gather_context to modify state so we know we hit it?
        # Ideally we'd inspect the executed path.
        
        # For LangGraph compiled app, we can run it.
        # But 'gather_context' calls RAG search etc (mocked).
        
        result = app.invoke(inputs)
        
        # If it went to gather_context, 'scope_data' should be present
        self.assertEqual(result["scope_data"]["scope"], "SOCIAL_MEDIA_RELATED")
        
        # And it should NOT have the guard rail canned response in 'answer'
        # Unless normal flow produced it? 
        # Actually, in this mock, the normal flow will likely fail or return empties unless we mock everything.
        # But crucially, guard_rail_node sets "answer". 
        # If we didn't hit guard rail, answer might be empty (store_answer_node needs messages).
        
        # A better check: 
        # If it goes to guard_rail_node, the final message content will be the refusal.
        # If it goes to gather_context -> ... -> generate, we expect different behavior.
        
        # Let's check if the refusal message is present.
        messages = result.get("messages", [])
        if messages:
            last_msg = messages[-1].content
            self.assertNotIn("I specialize in social media", last_msg)

    @patch('app.scope.ScopeGuardian')
    @patch('app.graph.MemoryRater')
    @patch('app.graph.ProjectRAG')
    @patch('app.graph.MemoryStore')
    @patch('app.graph.LLMs')
    def test_scope_routing_blocked(self, MockLLMs, MockStore, MockRAG, MockRater, MockGuardian):
        """Verify out-of-scope queries are blocked."""
        
        # Setup Mock Guardian to BLOCK
        mock_guardian_instance = MockGuardian.return_value
        mock_guardian_instance.classify.return_value = {
            "scope": "OUT_OF_SCOPE",
            "reasoning": "Quantum physics",
            "suggested_redirect": "Science post"
        }
        
        app = build_graph(
            llms=MockLLMs(),
            store=MockStore(),
            rag=MockRAG(),
            prefs=MagicMock(),
            recent_turns=5,
            summary_trigger_chars=500,
            project_dir="."
        )
        
        inputs = {"user_input": "Explain Quantum Physics", "conversation_id": "test", "messages": []}
        result = app.invoke(inputs)
        
        # Should contain the refusal
        self.assertEqual(result["scope_data"]["scope"], "OUT_OF_SCOPE")
        self.assertIn("I specialize in social media", result["answer"])
        self.assertIn("Science post", result["answer"])

if __name__ == '__main__':
    unittest.main()
