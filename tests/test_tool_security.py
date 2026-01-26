"""
Verification for Layer 2 Tool Security (Defense in Depth).
"""
import pytest
from unittest.mock import patch
from app.graph import run_tools_node
from langchain_core.messages import AIMessage, ToolMessage

class MockTool:
    def __init__(self, name):
        self.name = name
    async def ainvoke(self, args):
        return f"Executed {self.name}"

@pytest.mark.asyncio
async def test_layer2_block_restricted_tool():
    # Setup Mocks
    mocks = [MockTool("schedule_post"), MockTool("generate_media_asset")]
    
    with patch("app.graph._tools", mocks):
        # Setup State: Branding Domain (Does NOT allow schedule_post)
        state = {
            "creative_domain": "BRANDING",
            "execution_mode": "EXECUTE",
            "messages": [
                AIMessage(content="Let's schedule that.", tool_calls=[
                    {"name": "schedule_post", "args": {}, "id": "call_1"},
                    {"name": "generate_media_asset", "args": {}, "id": "call_2"}
                ])
            ]
        }
        
        # Run Node
        result = await run_tools_node(state)
        messages = result["messages"]
        
        # Assertions
        assert len(messages) == 2
        
        # 1. schedule_post should be BLOCKED (Error message)
        assert messages[0].name == "schedule_post"
        assert "Restricted in domain 'BRANDING'" in messages[0].content
        
        # 2. generate_media_asset should be ALLOWED (Executed)
        assert messages[1].name == "generate_media_asset"
        assert "Executed generate_media_asset" in messages[1].content

@pytest.mark.asyncio
async def test_layer2_block_mode_violation():
    mocks = [MockTool("generate_media_asset")]
    
    with patch("app.graph._tools", mocks):
        # Setup State: Collecting Mode (Only SAFE tools allowed)
        state = {
            "creative_domain": "BRANDING",
            "execution_mode": "COLLECTING",
            "messages": [
                AIMessage(content="Drafting...", tool_calls=[
                    {"name": "generate_media_asset", "args": {}, "id": "call_3"}
                ])
            ]
        }
        
        # Run Node
        result = await run_tools_node(state)
        messages = result["messages"]
        
        # Assertions: Should block because mode != EXECUTE and tool is not SAFE
        assert len(messages) == 1
        assert "Requires EXECUTE mode (Current: COLLECTING)" in messages[0].content
