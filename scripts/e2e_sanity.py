"""
E2E Sanity Check Script (Simulation).
Simulates the critical user journeys without spinning up the full server.
"""
import asyncio
import logging
from app.graph import control_decision_node, run_tools_node, State, UNKNOWN_DOMAIN
from app.tool_policy import DOMAIN_TOOLS_MAP

# Setup Logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Mocks
class MockController:
    async def run(self, packet):
        # Determine strict output based on "user_message" in packet to simulate LLM behavior
        msg = packet.get("user_message", "").lower()
        
        if "brand kit" in msg:
             # Case A: Brand Kit
             return {
                 "next_node": "store_answer",
                 "execution_mode": "COLLECTING",
                 "approval_required": False,
                 "questions": ["What is your industry?"],
                 "missing_fields": ["industry", "vibe"],
                 "creative_domain": "BRANDING",
                 "domain_brief_patch": {"brand_name": "Cuppies"}, # Extract from "Cuppies"
                 "confidence": 0.95
             }
             
        if "industry is tech" in msg:
             # Case A Part 2: Answer
             return {
                 "next_node": "build_prompt",
                 "execution_mode": "EXECUTE",
                 "approval_required": False,
                 "domain_brief_patch": {"industry": "tech", "vibe": "modern"}, # Simulating concise filling
                 "intent_confirmed": True
             }
             
        if "schedule a post" in msg:
            # Case B: Tool Misuse (Controller might TRY to allow it, or be confused)
            # Let's say controller says "Execute" but Graph should block it if domain locked
             return {
                 "next_node": "run_tools",
                 "execution_mode": "EXECUTE", # Trying to execute
                 "approval_required": False,
                 "creative_domain": "ECOMMERCE" # Trying to switch? or respecting lock?
                 # If locked, this explicit domain output should be ignored.
             }

        if "build a website" in msg:
             # Case C: Domain Switch
             return {
                 "next_node": "store_answer",
                 "execution_mode": "COLLECTING",
                 "creative_domain": "WEB" # Attempting switch
             }
             
        return {"next_node": "store_answer", "execution_mode": "COLLECTING", "approval_required": False}

import app.graph
app.graph._controller = MockController()
# Mock tools for run_tools_node (already verified in unit test, but good for E2E flow)
class MockTool:
    def __init__(self, name): self.name = name
    async def ainvoke(self, args): return f"Executed {self.name}"
app.graph._tools = [MockTool("schedule_post"), MockTool("generate_media_asset")]


async def run_scenario_a():
    print("\n--- SCENARIO A: Brand Kit Flow ---")
    state = {
        "user_input": "Design a brand kit for Cuppies",
        "messages": [],
        "domain_brief": {},
        "creative_domain": UNKNOWN_DOMAIN
    }
    
    # turn 1
    state = await control_decision_node(state)
    print(f"Turn 1 Domain: {state.get('creative_domain')}")
    print(f"Turn 1 Mode: {state.get('execution_mode')}")
    print(f"Turn 1 Questions: {state.get('messages')[-1].content if state.get('messages') else 'None'}")
    
    assert state["creative_domain"] == "BRANDING"
    assert state["execution_mode"] == "COLLECTING" # Missing industry
    
    # turn 2 (User answers)
    state["user_input"] = "My industry is tech"
    # CLEAR messages to simulate new turn (in graph this is additive, but for node test we reset input)
    state["messages"] = [] 
    
    state = await control_decision_node(state)
    
    debug_msg = (
        f"DEBUG STATE:\n"
        f"Mode: {state.get('execution_mode')}\n"
        f"Brief: {state.get('domain_brief')}\n"
        f"Missing: {state.get('domain_missing_fields')}\n"
        f"Route: {state.get('route')}\n"
        f"Locked: {state.get('intent_confirmed')}"
    )
    
    if state["execution_mode"] != "EXECUTE":
        raise Exception(f"Test Failed! State did not latch to EXECUTE.\n{debug_msg}")

    assert state["execution_mode"] == "EXECUTE"
    assert state["domain_brief"].get("industry") == "tech"
    assert state.get("intent_confirmed") is True

async def run_scenario_b_c():
    print("\n--- SCENARIO B/C: Locking & Tool Security ---")
    # Locked State (From Scenario A finish)
    state = {
        "user_input": "",
        "creative_domain": "BRANDING",
        "intent_confirmed": True, # LOCKED
        "execution_mode": "EXECUTE",
        "messages": [],
        "domain_brief": {"brand_name": "Cuppies"}
    }
    
    # Case B: Tool Misuse
    # User asks to schedule post. Controller might try.
    # We call run_tools_node directly to verify Layer 2, 
    # OR control_decision to verify Layer 1 is ignored?
    # Let's test the Lock Logic in control_decision first.
    
    state["user_input"] = "Now build a website"
    # Controller mock will try to return WEB
    state = await control_decision_node(state)
    
    print(f"Post-Switch Domain: {state['creative_domain']}")
    # Should STILL be BRANDING because it was locked!
    assert state["creative_domain"] == "BRANDING" 
    
    # Case C: Tool Misuse
    # Only allowed tools for BRANDING are generate_media_asset.
    # If we artificially inject a tool call for schedule_post:
    from langchain_core.messages import AIMessage
    state["messages"] = [AIMessage(content="Bad tool", tool_calls=[{"name": "schedule_post", "args": {}, "id": "1"}])]
    state["execution_mode"] = "EXECUTE" # Allowed mode...
    
    state = await run_tools_node(state)
    res = state["messages"][0]
    print(f"Tool Result: {res.content}")
    assert "Error" in res.content and "restricted" in res.content

if __name__ == "__main__":
    asyncio.run(run_scenario_a())
    asyncio.run(run_scenario_b_c())
