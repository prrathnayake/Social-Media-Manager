"""
Verification Test for Streamlined Execution
"""
import pytest
from unittest.mock import MagicMock, patch
from app.graph import build_graph, State

from langchain_core.messages import AIMessage

@patch("app.graph.emit")
@patch("app.llms.LLMs")
@patch("memory.core.MemoryStore")
@patch("app.rag.ProjectRAG")
@patch("app.scope.ScopeGuardian")
@patch("app.processors.ResearchGate")
@patch("app.processors.InspirationGate")
@patch("app.processors.FactSynthesizer")
@patch("app.processors.PatternExtractor")
@patch("app.processors.MemoryRater")
def test_bypass_execution(
    MockRater, MockPattern, MockFact, MockInspo, MockResearch, MockGuard,
    MockRAG, MockStore, MockLLMs, mock_emit
):
    # Setup Mocks
    llms = MagicMock()
    llms.chat.bind_tools.return_value = MagicMock()
    store = MockStore()
    rag = MockRAG()
    prefs = MagicMock()
    
    # Configure Mocks to avoid JSON serialization errors
    prefs.load_preferences.return_value = {"theme": "dark"}
    store.get_summary.return_value = "Summary"
    store.get_recent.return_value = []
    store.get_user_pinned_memories.return_value = []
    
    # Mock RAG/Memory search
    rag.search.return_value = [] # Return list, not Mock
    MockGuard.return_value.classify.return_value = {"scope": "SOCIAL_MEDIA_RELATED"}
    
    # 1. Build Graph
    app_graph = build_graph(
        llms, store, rag, prefs, 5, 1000, "tests/data/test_project"
    )
    
    # CASE: User confirms "generate now" for implied IMAGE_GENERATION
    # We simulate a state where previous turn established intent.
    state_input = {
        "user_input": "generate now",
        "conversation_id": "test_streamline",
        "messages": [],
        "user_id": "u1", "user_tier": "FREE",
        "recent": [],
        "retrieved_docs": "",
        "organic_memories": "",
        "pinned_memories": "",
        "summary": "",
        "preferences": "",
        "research_facts": "",
        "verified_notes": "",
        "inspiration_samples": "",
        "design_patterns": "",
        "image_brief": {},
        "target_platform": "instagram",
        # IMPORTANT: Previous interaction data
        "scope_data": {"intent": "IMAGE_GENERATION"},
        "intent_confirmed": False 
    }
    
    # Run Graph
    # We expect the graph to:
    # 1. Detect "generate now" -> Set intent_confirmed = True (in scope_node)
    # 2. Skip Research/Inspiration (via greeting_router)
    # 3. Go to build_prompt -> generate
    
    # Since we can't inspect internal transitions easily, we check:
    # - Did ResearchGate run? (MockResearch.run should NOT be called)
    # - Did InspirationGate run? (MockInspo.run should NOT be called)
    
    # We need to make sure the graph actually RUNS completely.
    # The 'generate' node calls llm_with_tools.invoke.
    llms.chat.bind_tools.return_value.invoke.return_value = AIMessage(content="Done")
    
    try:
        final_state = app_graph.invoke(state_input)
    except Exception as e:
        pytest.fail(f"Graph execution failed: {e}")
        
    # Verify Intent Confirmation
    assert final_state["intent_confirmed"] is True
    assert final_state["confirmed_intent"] == "IMAGE_GENERATION"
    
    # Verify Bypass (Mock calls should be 0)
    # Note: MockResearch is the CLASS. The instance is what's called.
    # In build_graph: research_gate = ResearchGate(utility_llm)
    # So we check the instance.
    
    research_instance = MockResearch.return_value
    inspo_instance = MockInspo.return_value
    
    assert research_instance.run.call_count == 0, "ResearchGate should have been bypassed!"
    assert inspo_instance.run.call_count == 0, "InspirationGate should have been bypassed!"
    
    print("✅ Bypass logic verified.")

if __name__ == "__main__":
    # Manually run if needed, but pytest is preferred
    pass
