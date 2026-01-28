"""
Verification for Safe Preference Memory Implementation.
"""
import pytest
import asyncio
from typing import Dict, Any, List
from unittest.mock import MagicMock, AsyncMock
from app.processors import MemoryRater
from app.graph import rate_memory_node, State

class MockLLM:
    def bind_tools(self, tools): return self
    async def ainvoke(self, *args, **kwargs):
        # Return a message object with content
        m = MagicMock()
        m.content = '{"memories": [{"key": "brand_colors", "value": "blue", "source": "user", "confidence": 1.0}]}'
        return m

class MockWrapper:
    def __init__(self):
        self.llm = MockLLM()

class MockMemoryStore:
    def __init__(self):
        self.memories = []
    def add_memory(self, content, source, scope="project", **kwargs):
        self.memories.append({"content": content, "source": source, "scope": scope})

@pytest.mark.asyncio
async def test_memory_rater_domain_allowlist():
    # Setup
    llms = MagicMock()
    llms.t0 = MockWrapper() 
    
    # Mock behavior for the wrapper's llm
    async def mock_invoke(*args, **kwargs):
        m = MagicMock()
        m.content = '{"memories": [{"key": "brand_colors", "value": "blue", "source": "user", "confidence": 1.0}]}'
        return m
    
    llms.t0.llm.ainvoke = mock_invoke

    rater = MemoryRater(llms)
    
    # 1. Branding (Allowed Key)
    res = await rater.run("I like blue", "", domain="BRANDING")
    assert len(res["new"]) == 1
    assert "brand_colors" in res["new"][0]["content"]
    
    # 2. Branding (Blocked Key)
    async def mock_blocked_invoke(*args, **kwargs):
        m = MagicMock()
        m.content = '{"memories": [{"key": "pricing_display", "value": "hidden", "confidence": 1.0}]}'
        return m
    llms.t0.llm.ainvoke = mock_blocked_invoke
    
    res = await rater.run("Hide prices", "", domain="BRANDING")
    assert len(res["new"]) == 0 # Should be blocked

@pytest.mark.asyncio
async def test_rate_memory_node_execution_mode_gate():
    # Setup State
    from langchain_core.messages import AIMessage
    state = {
        "execution_mode": "COLLECTING",
        "user_input": "I like blue",
        "messages": [AIMessage(content="prev")],
        "creative_domain": "BRANDING",
        "conversation_id": "test_1"
    }
    
    # Run Node (Should SKIP because not EXECUTE)
    import app.graph
    app.graph._organic_memory = MockMemoryStore()
    app.graph._memory_rater = MagicMock()
    
    await rate_memory_node(state)
    assert len(app.graph._organic_memory.memories) == 0
    
    # Run Node (EXECUTE)
    state["execution_mode"] = "EXECUTE"
    app.graph._memory_rater.run = AsyncMock(return_value={"new": [{"content": "brand_colors: blue", "importance": 5}]})
    
    await rate_memory_node(state)
    assert len(app.graph._organic_memory.memories) == 1
    assert "brand_colors: blue" in app.graph._organic_memory.memories[0]["content"]
