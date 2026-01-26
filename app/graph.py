"""
LangGraph orchestration module.
Defines the agent workflow: retrieve → load memory → respond → persist → summarize.
"""
from __future__ import annotations
from typing import TypedDict, List, Tuple, Any, Annotated
import json
import os
import uuid
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage, BaseMessage

from memory.core import MemoryStore
from app.rag import ProjectRAG
from app.llms import LLMs
from app.tools.core import calc, make_rag_search_tool
from app.logger import get_logger
from app.events import emit
from app.processors import (
    ResearchGate, InspirationGate, FactSynthesizer, 
    PatternExtractor, MemoryRater, ControlDecision, QualityGate,
    IntentClarifier, needs_intent_clarification
)
from app.config import settings
from app.prompts import get_summarize_prompt
from app.usage import UsageGuard, UnitType, QuotaExceededError
from app.guards import is_approval, is_delegation, BRAND_DEFAULTS

# Initialize logger
logger = get_logger()

class State(TypedDict, total=False):
    conversation_id: str
    user_input: str
    messages: Annotated[List[BaseMessage], add_messages]
    compiled_messages: List[BaseMessage]
    route: str | None
    execution_mode: str
    approval_required: bool
    awaiting_user: bool
    skip_nodes: List[str]
    missing_fields: List[str]
    plan: dict | None
    draft_prompts: dict | None
    facts_user: dict
    scratch: dict
    last_controller_decision: dict | None
    retrieved_docs: str
    organic_memories: str 
    pinned_memories: str
    summary: str
    preferences: dict
    recent: List[Tuple[str, str]]
    image_brief: dict 
    prompt_state: str 
    needs_research: bool
    research_queries: List[str]
    research_facts: str
    verified_notes: str
    needs_inspiration: bool
    inspiration_queries: List[str]
    inspiration_samples: str
    design_patterns: str
    answer: str
    scope_data: dict
    intent_confirmed: bool
    confirmed_intent: str 
    detected_intent: str
    target_platform: str
    delegated: bool
    user_id: str
    user_tier: str
    project_dir: str
    research_done: bool
    research_attempts: int
    inspiration_done: bool
    clarification_attempts: int
    confidence: float
    intent_id: str
    last_intent_id: str
    tool_fatal_error: bool

# --- GLOBALS (Initialized in build_graph) ---
_llms = None
_store = None
_rag = None
_prefs = None
_recent_turns = 12
_summary_trigger_chars = 12000
_project_dir = None
_organic_memory = None
_controller = None
_tools = []
_research_gate = None
_inspiration_gate = None
_fact_synthesizer = None
_pattern_extractor = None
_memory_rater = None

# --- ROUTING LOGIC ---

def router(state: State):
    target = state.get("route", "store_answer")
    mode = state.get("execution_mode")
    approval = state.get("approval_required")
    skip_nodes = state.get("skip_nodes", [])
    
    if mode == "EXECUTE" or state.get("intent_confirmed"):
        if target not in ["build_prompt", "generate", "run_tools", "persist", "rate_memory"]:
            logger.info(f"Router: Forcing build_prompt in EXECUTE mode (target was {target})")
            return "build_prompt"
                
    if target in skip_nodes:
        if target == "research_gate": return "inspiration_gate"
        elif target == "inspiration_gate": return "control_decision"
        return "control_decision"

    clarification_attempts = state.get("clarification_attempts", 0)
    confidence = state.get("confidence", 0.0)
    if clarification_attempts >= 1 and confidence < 0.8:
        if target not in ["build_prompt", "run_tools"]:
             logger.warning("Router: Hard Stop - Max clarification reached. Forcing EXECUTE.")
             return "build_prompt"

    if approval and target in ["generate", "run_tools"]:
        logger.warning("Hard Guard: Blocked execution due to approval_required")
        return "store_answer"
        
    return target

edges_map = {
    "research_gate": "research_gate",
    "synthesize": "synthesize", 
    "inspiration_gate": "inspiration_gate",
    "extract_patterns": "extract_patterns",
    "build_prompt": "build_prompt",
    "store_answer": "store_answer"
}

# --- HELPERS ---

def build_decision_packet(state: State, user_msg: str) -> dict:
    return {
        "execution_mode": state.get("execution_mode", "COLLECTING"),
        "approval_required": state.get("approval_required", False),
        "awaiting_user": state.get("awaiting_user", False),
        "user_message": user_msg[:2000],
        "missing_fields": state.get("missing_fields", []),
        "facts_user": state.get("facts_user", {}),
        "scratch": {k:v for k,v in state.get("scratch", {}).items() if len(str(v)) < 1000},
        "constraints": ["Block generate if approval_required=True"],
        "last_route": state.get("route"),
        "research_done": state.get("research_done", False),
        "research_attempts": state.get("research_attempts", 0)
    }

INTENT_KEYWORDS = {
    "IMAGE_PROMPT_HELP": {"prompt", "nano banana", "image prompt", "how to write", "prompt for"},
    "IMAGE_GENERATION": {"generate image", "create image", "make image", "photo of", "picture of"},
    "SOCIAL_POST_CREATE": {"post", "caption", "model post", "write post", "create post"},
    "UTILITY_FILE_OP": {"convert", "resize", "thumbnail", "pdf text", "extract text"},
    "BRAND_DESIGN_PACKAGE": {"brand kit", "design package", "branding", "logo", "brand identity"}
}

def detect_intent_from_keywords(text: str) -> str | None:
    text_lower = text.lower()
    for intent, keywords in INTENT_KEYWORDS.items():
        if any(kw in text_lower for kw in keywords): return intent
    return None

EXECUTE_TOKENS = {
    "yes", "yep", "yeah", "sure", "ok", "okay", "go", "do it",
    "post", "ad", "story", "reel", "profile", "banner", "thumbnail",
    "confirm", "make it", "go ahead", "proceed", "execute", "visuals", "render"
}

def is_confirmation(text: str) -> bool:
    text_lower = text.lower().strip()
    return len(text_lower) < 30 and any(tok in text_lower for tok in EXECUTE_TOKENS)

def is_execute_command(text: str) -> bool:
    text_lower = text.lower().strip()
    return any(tok in text_lower for tok in EXECUTE_TOKENS)

# --- NODES ---

async def scope_node(state: State) -> State:
    if state.get("intent_confirmed", False): return state
    user_input = state["user_input"]
    prev_scope = state.get("scope_data", {})
    prev_intent = prev_scope.get("intent")
    
    if prev_intent and is_confirmation(user_input):
         state.update({"intent_confirmed": True, "confirmed_intent": prev_intent})
         return state
    
    detected = detect_intent_from_keywords(user_input)
    if detected:
        state["scope_data"] = {"scope": "SOCIAL_MEDIA_RELATED", "intent": detected}
        return state
        
    from app.scope import ScopeGuardian
    guardian = ScopeGuardian(_llms)
    emit("respond", "Checking task scope...")
    result = await guardian.classify(user_input)
    state["scope_data"] = result
    return state

def guard_rail_node(state: State) -> State:
    data = state.get("scope_data", {})
    scope_val = data.get("scope", "OUT_OF_SCOPE")
    msg = f"I specialize in social media content. This request seems outside my scope."
    return {"messages": [AIMessage(content=msg)], "answer": msg}

def gather_context_node(state: State) -> State:
    emit("retrieve", "Gathering process context...")
    def fetch_rag():
        docs = _rag.search(state["user_input"], k=4)
        return "\n\n".join([d.page_content for d in docs]) if docs else ""
    def fetch_organic():
        if _organic_memory:
            mems = _organic_memory.search(state["user_input"], k=3)
            return "\n".join([f"- {m}" for m in mems]) if mems else ""
        return ""
    def fetch_db():
        cid = state["conversation_id"]
        return {
            "summary": _store.get_summary(cid),
            "recent": _store.get_recent(cid, limit=_recent_turns),
            "pinned": "\n".join([f"- {m}" for m in _store.get_user_pinned_memories()])
        }
    with ThreadPoolExecutor(max_workers=3) as executor:
        state["retrieved_docs"] = executor.submit(fetch_rag).result()
        state["organic_memories"] = executor.submit(fetch_organic).result()
        db_res = executor.submit(fetch_db).result()
        state.update({"summary": db_res["summary"], "recent": db_res["recent"], "pinned_memories": db_res["pinned"]})
    return state

async def control_decision_node(state: State) -> State:
    user_input = state["user_input"]
    if is_approval(user_input):
        state.update({"execution_mode": "EXECUTE", "intent_confirmed": True, "route": "build_prompt", "approval_required": False})
        return state
    if state.get("intent_confirmed", False):
         state.update({"route": "build_prompt", "execution_mode": "EXECUTE", "approval_required": False})
         return state
    
    packet = build_decision_packet(state, user_input)
    emit("respond", "Deciding next step...")
    decision = await _controller.run(packet)
    state.update({
        "route": decision.get("next_node"),
        "execution_mode": decision.get("execution_mode"),
        "approval_required": decision.get("approval_required"),
        "awaiting_user": bool(decision.get("questions")),
        "skip_nodes": decision.get("skip_nodes", []),
        "last_controller_decision": decision
    })
    
    if state["approval_required"] and state["route"] in ["build_prompt", "generate", "run_tools"]:
         state["route"] = "store_answer"
    
    if decision.get("questions"):
        state["messages"].append(AIMessage(content="\n".join(decision["questions"])))
    return state

async def research_gate_node(state: State) -> State:
    state["research_attempts"] = state.get("research_attempts", 0) + 1
    result = await _research_gate.run(state["user_input"], f"Context: {state.get('summary')}")
    state.update({"needs_research": result.get("needs_research"), "research_queries": result.get("queries", []), "research_done": True})
    return state

async def research_collect_node(state: State) -> State:
    queries = state.get("research_queries", [])[:3]
    if not queries: return state
    from app.agent_tools import search_web
    raw = [await search_web.ainvoke({"query": q}) for q in queries]
    state["research_facts"] = "\n\n".join(raw)
    return state

async def synthesize_facts_node(state: State) -> State:
    facts = state.get("research_facts")
    if facts:
        res = await _fact_synthesizer.run(facts)
        state["verified_notes"] = "\n".join([f"- {n['note']}" for n in res.get("verified_notes", [])])
    return state

async def inspiration_gate_node(state: State) -> State:
    if state.get("inspiration_done"): return state
    res = await _inspiration_gate.run(state["user_input"], "")
    state.update({"needs_inspiration": res.get("needs_inspiration"), "inspiration_queries": res.get("queries", []), "inspiration_done": True})
    return state

async def inspiration_collect_node(state: State) -> State:
    queries = state.get("inspiration_queries", [])[:3]
    if not queries: return state
    from app.agent_tools import search_web
    res = [await search_web.ainvoke({"query": q}) for q in queries]
    state["inspiration_samples"] = "\n\n".join(res)
    return state

async def extract_patterns_node(state: State) -> State:
    samples = state.get("inspiration_samples")
    if samples:
        res = await _pattern_extractor.run(samples)
        state["design_patterns"] = json.dumps(res)
    return state

from app.prompt_compiler import builder
from app.agent_tools import ImageBrief

def build_prompt_node(state: State) -> State:
    res = builder.build(call_id="agent.system", variables={
        "summary": state.get("summary", ""),
        "user_input": state["user_input"],
        "image_brief": json.dumps(state.get("image_brief", {}))
    })
    state["compiled_messages"] = [SystemMessage(content=res["final_prompt"]), HumanMessage(content=state["user_input"])]
    return state

async def generate_node(state: State) -> State:
    from app.llm_controller import run_llm
    res, _ = await run_llm(
        call_id="agent.system", 
        variables={"user_input": state["user_input"]},
        state=state,
        messages=state.get("compiled_messages") or state["messages"],
        tools=_tools,
        llms=_llms
    )
    return {"messages": [res]}

async def run_tools_node(state: State) -> State:
    last = state["messages"][-1]
    if not last.tool_calls: return state
    results = []
    for tc in last.tool_calls:
        name, args, call_id = tc["name"], tc["args"], tc["id"]
        tool = next((t for t in _tools if t.name == name), None)
        if tool:
            res = await tool.ainvoke(args)
            results.append(ToolMessage(tool_call_id=call_id, content=str(res), name=name))
    return {"messages": results}

def store_answer_node(state: State) -> State:
    last = state["messages"][-1]
    state["answer"] = last.content if isinstance(last, AIMessage) else ""
    return state

def persist_node(state: State) -> State:
    cid = state["conversation_id"]
    _store.add_message(cid, "user", state["user_input"])
    _store.add_message(cid, "assistant", state["answer"])
    return state

async def rate_memory_node(state: State) -> State:
    if not _organic_memory or state.get("execution_mode") != "EXECUTE": return state
    res = await _memory_rater.run(state["user_input"], "")
    for m in res.get("new", []):
        if m.get("importance", 0) >= 3:
            _organic_memory.add_memory(content=m["content"], source="user")
    return state

async def maybe_summarize_node(state: State) -> State:
    full = _store.get_full_text(state["conversation_id"])
    if len(full) >= _summary_trigger_chars:
        from app.llm_controller import run_llm
        res, _ = await run_llm(call_id="memory.summarize", variables={"prompt": full}, state=state, llms=_llms)
        _store.set_summary(state["conversation_id"], res.content)
    return state

async def qa_gate_node(state: State) -> State:
    if state.get("execution_mode") != "EXECUTE": return state
    from app.processors import QualityGate
    qa = QualityGate(_llms)
    res = await qa.run(state["user_input"], "")
    if not res.get("pass", True):
        msg = "QA Check found issues. Please review."
        state.update({"execution_mode": "PROPOSE", "approval_required": True, "awaiting_user": True, "answer": msg})
        return {"messages": [AIMessage(content=msg)], "answer": msg}
    return state

def build_graph(llms, store, rag, prefs, recent_turns, summary_trigger_chars, project_dir, organic_memory=None):
    global _llms, _store, _rag, _prefs, _recent_turns, _summary_trigger_chars, _project_dir, _organic_memory, _controller, _tools, _research_gate, _inspiration_gate, _fact_synthesizer, _pattern_extractor, _memory_rater
    _llms, _store, _rag, _prefs, _recent_turns, _summary_trigger_chars, _project_dir, _organic_memory = llms, store, rag, prefs, recent_turns, summary_trigger_chars, project_dir, organic_memory
    
    _controller = ControlDecision(llms)
    _research_gate = ResearchGate(llms)
    _inspiration_gate = InspirationGate(llms)
    _fact_synthesizer = FactSynthesizer(llms)
    _pattern_extractor = PatternExtractor(llms)
    _memory_rater = MemoryRater(llms)
    
    # Tools setup
    from app.agent_tools import generate_social_content, generate_media_asset, schedule_post, update_image_brief, search_web
    from app.tools.vision import analyze_image
    from app.tools.memory import make_memory_tools
    _tools = [calc, make_rag_search_tool(rag), generate_social_content, generate_media_asset, schedule_post, update_image_brief, search_web, analyze_image]
    if organic_memory: _tools.extend(make_memory_tools(organic_memory))
    
    g = StateGraph(State)
    g.add_node("scope_node", scope_node)
    g.add_node("guard_rail", guard_rail_node)
    g.add_node("gather_context", gather_context_node)
    g.add_node("control_decision", control_decision_node)
    g.add_node("research_gate", research_gate_node)
    g.add_node("research_collect", research_collect_node)
    g.add_node("synthesize", synthesize_facts_node)
    g.add_node("inspiration_gate", inspiration_gate_node)
    g.add_node("inspiration_collect", inspiration_collect_node)
    g.add_node("extract_patterns", extract_patterns_node)
    g.add_node("build_prompt", build_prompt_node)
    g.add_node("generate", generate_node)
    g.add_node("run_tools", run_tools_node)
    g.add_node("store_answer", store_answer_node)
    g.add_node("persist", persist_node)
    g.add_node("rate_memory", rate_memory_node)
    g.add_node("summarize", maybe_summarize_node)
    g.add_node("qa_gate", qa_gate_node)
    
    g.set_entry_point("scope_node")
    g.add_conditional_edges("scope_node", lambda s: "gather_context" if s.get("scope_data", {}).get("scope") in ["SOCIAL_MEDIA_RELATED", "AMBIGUOUS"] else "guard_rail")
    g.add_edge("guard_rail", "store_answer")
    g.add_edge("gather_context", "control_decision")
    g.add_conditional_edges("control_decision", router, edges_map)
    g.add_edge("research_gate", "research_collect")
    g.add_edge("research_collect", "synthesize")
    g.add_edge("synthesize", "control_decision")
    g.add_edge("inspiration_gate", "inspiration_collect")
    g.add_edge("inspiration_collect", "extract_patterns")
    g.add_edge("extract_patterns", "control_decision")
    g.add_edge("build_prompt", "generate")
    g.add_conditional_edges("generate", lambda s: "run_tools" if s["messages"][-1].tool_calls else "qa_gate")
    g.add_edge("run_tools", "generate")
    g.add_edge("qa_gate", "store_answer")
    g.add_edge("store_answer", "persist")
    g.add_edge("persist", "rate_memory")
    g.add_edge("rate_memory", "summarize")
    g.add_edge("summarize", END)
    
    return g.compile()
