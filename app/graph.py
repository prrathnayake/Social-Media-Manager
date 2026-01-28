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
from app.specs import DOMAINS, UNKNOWN_DOMAIN, DOMAIN_MIN_SPEC, DOMAIN_DEFAULTS, validate_and_patch_domain_brief
from app.domain_tools import detect_domain, detect_job_type, extract_brief_patch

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

    # --- Creative Domain Taxonomy ---
    creative_domain: str
    domain_confidence: float
    job_type: str | None
    domain_brief: dict
    domain_missing_fields: List[str]

# --- GLOBALS ---
_llms = None
_store = None
_rag = None
_global_rag = None # NEW
_prefs = None
_recent_turns = 12
_summary_trigger_chars = 12000
_project_dir = None
_organic_memory = None
_global_memory = None
_controller = None
_tools = []
_research_gate = None
_inspiration_gate = None
_fact_synthesizer = None
_pattern_extractor = None
_memory_rater = None
_knowledge_router = None # NEW

# ...

def gather_context_node(state: State) -> State:
    emit("retrieve", "Gathering process context...")
    
    # 0. Route Global Knowledge
    # Note: Using asyncio run in thread if needed, or better, make this node async?
    # LangGraph nodes can be async. Let's make gather_context_node async if possible.
    # But wait, gather_context_node is def (sync) in current file map? 
    # Let's check signature. The original file showed `def gather_context_node`.
    # We can invoke async runner inside or just make it async.
    # For safety, let's keep it sync wrapper or check if we can switch to async.
    # Actually, ThreadPoolExecutor is used below, so it's sync.
    # We'll use a helper to run async router.
    
    from app.llm_controller import run_llm # ensure import if used, but router uses it internally
    
    selected_categories = []
    if _knowledge_router:
        # We need to run this async method synchronously here or change node to async
        import asyncio
        try:
             # simple loop for now
             selected_categories = asyncio.run(_knowledge_router.run(state["user_input"]))
        except Exception as e:
             logger.warning(f"Failed to route knowledge: {e}")
             # Fallback: could default to all or none. None is safer.

    def fetch_rag():
        # 1. Project RAG (Standard)
        docs = _rag.search(state["user_input"], k=4)
        project_txt = "\n\n".join([d.page_content for d in docs]) if docs else ""
        
        # 2. Global Knowledge (New)
        if hasattr(_rag, "knowledge_dir") and selected_categories: # Check if _rag is GlobalRAG? No, _rag is ProjectRAG.
             # We need access to GlobalRAG. 
             # Wait, in the graph, `_rag` is typically ProjectRAG.
             # We need a `_global_rag` instance or access method.
             # The plan didn't explicitly add `_global_rag` global var, but we should.
             pass
        return project_txt

    # REVISIT: We need _global_rag in globals.
    pass 

# ... (rest of file)

# ... (Previous code)

def gather_context_node(state: State) -> State:
    emit("retrieve", "Gathering process context...")
    def fetch_rag():
        docs = _rag.search(state["user_input"], k=4)
        return "\n\n".join([d.page_content for d in docs]) if docs else ""
    def fetch_organic():
        # Search BOTH Project and Global memories
        context_parts = []
        
        # 1. Global (User Preferences)
        if _global_memory:
            g_mems = _global_memory.search(state["user_input"], k=3)
            if g_mems:
                context_parts.append("GLOBAL PREFERENCES:\n" + "\n".join([f"- {m}" for m in g_mems]))
        
        # 2. Project (Facts/Decisions)
        if _organic_memory:
            p_mems = _organic_memory.search(state["user_input"], k=3)
            if p_mems:
                context_parts.append("PROJECT CONTEXT:\n" + "\n".join([f"- {m}" for m in p_mems]))
                
        return "\n\n".join(context_parts)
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

# ... (Previous code)

async def rate_memory_node(state: State) -> State:
    # Safe Preference Memory (Hardened)
    if not _organic_memory or state.get("execution_mode") != "EXECUTE": 
        return state

    last = state["messages"][-1]
    if "Error:" in last.content and "restricted" in last.content:
        return state
        
    from app.specs import UNKNOWN_DOMAIN
    domain = state.get("creative_domain", UNKNOWN_DOMAIN)

    # Note: We pass rag_context as empty for now, but in future could pass prev context to avoid dupes
    res = await _memory_rater.run(state["user_input"], "", domain=domain)
    
    for m in res.get("new", []):
        if m.get("importance", 0) >= 3:
            content = m["content"]
            scope = m.get("scope", "PROJECT").upper()
            
            # ROUTING LOGIC
            if scope == "GLOBAL" and _global_memory:
                 _global_memory.add_memory(content=content, source="user", scope="global")
                 logger.info(f"Saved GLOBAL preference: {content}")
            else:
                 # Default to Project
                 _organic_memory.add_memory(content=content, source="user", scope="project")
                 logger.info(f"Saved PROJECT memory for {domain}: {content}")
            
    return state

# ... (Previous code)

def build_graph(llms, store, rag, prefs, recent_turns, summary_trigger_chars, project_dir, organic_memory=None, global_memory=None):
    global _llms, _store, _rag, _prefs, _recent_turns, _summary_trigger_chars, _project_dir, _organic_memory, _global_memory, _controller, _tools, _research_gate, _inspiration_gate, _fact_synthesizer, _pattern_extractor, _memory_rater
    _llms, _store, _rag, _prefs, _recent_turns, _summary_trigger_chars, _project_dir, _organic_memory, _global_memory = llms, store, rag, prefs, recent_turns, summary_trigger_chars, project_dir, organic_memory, global_memory
    
    _controller = ControlDecision(llms)
    # ... (Rest of function)
    
    # Tools setup
    from app.agent_tools import generate_social_content, generate_media_asset, schedule_post, update_image_brief, search_web
    from app.tools.vision import analyze_image
    from app.tools.memory import make_memory_tools
    _tools = [calc, make_rag_search_tool(rag), generate_social_content, generate_media_asset, schedule_post, update_image_brief, search_web, analyze_image]
    if organic_memory: _tools.extend(make_memory_tools(organic_memory))
    # NOTE: We can add global memory tools here too if we want manual control, but for now purely implicit.
    
    g = StateGraph(State)
    # ... (Rest of graph definition)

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
        "creative_domain": state.get("creative_domain", UNKNOWN_DOMAIN),
        "job_type": state.get("job_type"),
        "domain_brief": state.get("domain_brief", {}),
        "domain_missing_fields": state.get("domain_missing_fields", []),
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
    
    # --- Global Knowledge Routing ---
    selected_categories = []
    if _knowledge_router:
        try:
            # Run async router synchronously via asyncio.run (simple blocking)
            import asyncio
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            
            if not loop:
                 selected_categories = asyncio.run(_knowledge_router.run(state["user_input"]))
            else:
                 # If loop exists (e.g. testing), we skip or need async redesign.
                 # For now, safe failover.
                 pass
                 
        except Exception as e:
            logger.warning(f"Knowledge routing failed: {e}")

    def fetch_rag():
        # 1. Project RAG (Standard)
        docs = _rag.search(state["user_input"], k=4)
        project_txt = "\n\n".join([d.page_content for d in docs]) if docs else ""
        
        # 2. Global Knowledge (New)
        knowledge_txt = ""
        if _global_rag and selected_categories:
             try:
                 k_docs = _global_rag.search(state["user_input"], k=3, categories=selected_categories)
                 if k_docs:
                     knowledge_txt = "KNOWLEDGE GUIDELINES:\n" + "\n\n".join([d.page_content for d in k_docs])
             except Exception as e:
                 logger.warning(f"Global RAG search failed: {e}")

        combined = []
        if knowledge_txt: combined.append(knowledge_txt)
        if project_txt: combined.append(project_txt)
        return "\n\n---\n\n".join(combined)

    def fetch_organic():
        # Search BOTH Project and Global memories
        context_parts = []
        
        # 1. Global (User Preferences)
        if _global_memory:
            g_mems = _global_memory.search(state["user_input"], k=3)
            if g_mems:
                context_parts.append("GLOBAL PREFERENCES:\n" + "\n".join([f"- {m}" for m in g_mems]))
        
        # 2. Project (Facts/Decisions)
        if _organic_memory:
            p_mems = _organic_memory.search(state["user_input"], k=3)
            if p_mems:
                context_parts.append("PROJECT CONTEXT:\n" + "\n".join([f"- {m}" for m in p_mems]))
                
        return "\n\n".join(context_parts)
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
    """Central Brain: Decides next step and updates state mode."""
    user_input = state["user_input"]
    
    # --- 0. AWAITING USER HARD BLOCK ---
    if state.get("awaiting_user"):
        logger.info("Controller: Awaiting user response. Blocking autonomous execution.")
        state["route"] = "store_answer"
        state["execution_mode"] = "COLLECTING" 
        return state

    # --- 1. APPROVAL SIGNAL OVERRIDE (Pre-LLM) ---
    if is_approval(user_input):
        logger.info("Controller: Approval signal detected, latching intent to EXECUTE")
        state["execution_mode"] = "EXECUTE"
        state["intent_confirmed"] = True
        state["route"] = "build_prompt"
        state["approval_required"] = False
        state["skip_nodes"] = ["research_gate", "inspiration_gate"]
        return state
    
    # --- 2. PIPELINE LATCH (Hardening) ---
    if state.get("intent_confirmed", False) or state.get("execution_mode") == "EXECUTE":
         logger.info("Pipeline Latch: Forcing build_prompt")
         state.update({"route": "build_prompt", "execution_mode": "EXECUTE", "approval_required": False})
         return state

    # --- 3. DOMAIN DETECTION (Code-First) ---
    current_domain = state.get("creative_domain", UNKNOWN_DOMAIN)
    domain_locked = state.get("intent_confirmed") or state.get("execution_mode") == "EXECUTE"
    
    if not domain_locked and current_domain == UNKNOWN_DOMAIN:
        d_cand, d_conf = detect_domain(user_input)
        if d_conf > 0.4: 
            state["creative_domain"] = d_cand
            state["domain_confidence"] = d_conf
            current_domain = d_cand
            logger.info(f"Heuristic Domain Detected: {d_cand} ({d_conf})")
            
    if not state.get("job_type"):
        j_cand, j_conf = detect_job_type(user_input)
        if j_cand:
            state["job_type"] = j_cand
            logger.info(f"Job Type Detected: {j_cand}")

    # --- 4. BRIEF EXTRACTION & DEFAULTS ---
    current_brief = state.get("domain_brief", {})
    if current_domain != UNKNOWN_DOMAIN:
         defaults = DOMAIN_DEFAULTS.get(current_domain, {})
         for k, v in defaults.items():
             if k not in current_brief:
                 current_brief[k] = v
                 
         patch = extract_brief_patch(user_input, current_domain)
         if patch:
             current_brief.update(patch)
             
         state["domain_brief"] = current_brief

    # --- 5. MINIMUM SPEC CHECK ---
    missing_fields = []
    if current_domain != UNKNOWN_DOMAIN:
        required = DOMAIN_MIN_SPEC.get(current_domain, [])
        missing_fields = [f for f in required if f not in current_brief or not current_brief[f]]
        
    state["domain_missing_fields"] = missing_fields
    
    # --- 6. LLM CONTROLLER ---
    packet = build_decision_packet(state, user_input)
    emit("respond", "Deciding next step...")
    decision = await _controller.run(packet)
    
    # --- 7. UPDATE STATE FROM DECISION ---
    if decision.get("domain_brief_patch"):
        valid_patch, errors = validate_and_patch_domain_brief(state.get("domain_brief", {}), decision["domain_brief_patch"], state.get("creative_domain", UNKNOWN_DOMAIN))
        state["domain_brief"] = valid_patch
        if errors: logger.warning(f"Brief Validation Errors: {errors}")

    if not domain_locked:
        if decision.get("creative_domain") and decision["creative_domain"] in DOMAINS:
             state["creative_domain"] = decision["creative_domain"]
        if decision.get("job_type"):
             state["job_type"] = decision["job_type"]
    else:
        # Audit Log: Attempted Change while Locked
        proposed_domain = decision.get("creative_domain")
        if proposed_domain and proposed_domain != current_domain and proposed_domain in DOMAINS:
             logger.warning(f"AUDIT: Domain Lock Blocked Change. Locked={current_domain}, Attempted={proposed_domain}")

    state["route"] = decision.get("next_node")
    state["execution_mode"] = decision.get("execution_mode")
    state["approval_required"] = decision.get("approval_required")
    state["awaiting_user"] = bool(decision.get("questions"))
    state["skip_nodes"] = decision.get("skip_nodes", [])
    state["missing_fields"] = decision.get("missing_fields", [])
    state["last_controller_decision"] = decision
    
    if decision.get("questions"):
        state["messages"].append(AIMessage(content="\n".join(decision["questions"])))
        
    # FORCE BLOCK if specs missing (Pre-execution check)
    if state.get("creative_domain", UNKNOWN_DOMAIN) != UNKNOWN_DOMAIN:
        req = DOMAIN_MIN_SPEC.get(state["creative_domain"], [])
        still_missing = [f for f in req if f not in state.get("domain_brief", {}) or not state["domain_brief"][f]]
        if still_missing:
             if state["execution_mode"] == "EXECUTE":
                 logger.warning(f"Spec Guard: Blocking EXECUTE due to missing fields: {still_missing}")
                 state["execution_mode"] = "COLLECTING"
                 state["route"] = "store_answer"
                 state["approval_required"] = False
                 state["domain_missing_fields"] = still_missing
                 if not state.get("awaiting_user"):
                     msg = f"I need a bit more info for the {state['creative_domain']} brief. Missing: {', '.join(still_missing)}"
                     state["messages"].append(AIMessage(content=msg))
                     state["awaiting_user"] = True

    if state.get("approval_required") and state["route"] in ["build_prompt", "generate", "run_tools"]:
         state["route"] = "store_answer"
    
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
    # Map internal state keys to specific prompt variables
    # (prompt_compiler expects these names)
    prompt_vars = {
        "summary": state.get("summary", ""),
        "user_input": state["user_input"],
        "image_brief": json.dumps(state.get("image_brief", {})),
        "creative_domain_lower": state.get("creative_domain", "unknown").lower(),
        "prompt_state_lower": state.get("prompt_state", "gathering").lower(),
        "retrieved_docs": state.get("retrieved_docs", ""),
        "organic_memories": state.get("organic_memories", ""),
        "pinned_memories": state.get("pinned_memories", ""),
        "verified_notes": state.get("verified_notes", ""),
        "design_patterns": state.get("design_patterns", "{}"),
        "active_project": state.get("project_dir", "N/A"),
        "recent_messages": "\n".join([f"{m.type}: {m.content}" for m in state.get("messages", [])[-5:]])
    }
    
    print(f"DEBUG: build_prompt_node prompt_vars={list(prompt_vars.keys())}")
    res = builder.build(call_id="agent.system", variables=prompt_vars)
    state["compiled_messages"] = [SystemMessage(content=res["final_prompt"]), HumanMessage(content=state["user_input"])]
    return state

async def generate_node(state: State) -> State:
    from app.llm_controller import run_llm
    res, _ = await run_llm(
        call_id="agent.system", 
        variables={"user_input": state["user_input"]},
        state=state,
        messages=(state.get("compiled_messages") or []) + state["messages"],
        tools=_tools,
        llms=_llms
    )
    return {"messages": [res]}

async def run_tools_node(state: State) -> State:
    last = state["messages"][-1]
    if not getattr(last, "tool_calls", None): return state
    
    # Layer 2: Execution Gate
    from app.specs import UNKNOWN_DOMAIN
    from app.tool_policy import SAFE_TOOLS, get_domain_allowed_tools
    
    domain = state.get("creative_domain", UNKNOWN_DOMAIN)
    mode = state.get("execution_mode", "COLLECTING")
    
    allowed = set(SAFE_TOOLS)
    allowed.update(get_domain_allowed_tools(domain))
    
    results = []
    for tc in last.tool_calls:
        name, args, call_id = tc["name"], tc["args"], tc["id"]
        
        # Policy Check
        if name not in allowed:
            reason = f"Restricted in domain '{domain}'"
            logger.warning(f"Layer 2 Audit: name={name}, domain={domain}, mode={mode}, reason={reason}")
            results.append(ToolMessage(tool_call_id=call_id, content=f"Error: {reason}", name=name))
            continue
            
        # Mode Check (only SAFE tools allowed if not EXECUTE)
        if mode != "EXECUTE" and name not in SAFE_TOOLS:
             reason = f"Requires EXECUTE mode (Current: {mode})"
             logger.warning(f"Layer 2 Audit: name={name}, domain={domain}, mode={mode}, reason={reason}")
             results.append(ToolMessage(tool_call_id=call_id, content=f"Error: {reason}", name=name))
             continue

        tool = next((t for t in _tools if t.name == name), None)
        if tool:
            # Schema Check (Hardening)
            if hasattr(tool, "args_schema") and tool.args_schema:
                known_keys = tool.args_schema.schema().get("properties", {}).keys()
                unknown = [k for k in args.keys() if k not in known_keys]
                if unknown:
                    reason = f"Security Block: Unknown arguments {unknown}"
                    logger.warning(f"Layer 2 Audit: name={name}, domain={domain}, mode={mode}, reason={reason}")
                    results.append(ToolMessage(tool_call_id=call_id, content=f"Error: {reason}", name=name))
                    continue

            try:
                res = await tool.ainvoke(args)
                results.append(ToolMessage(tool_call_id=call_id, content=str(res), name=name))
            except Exception as e:
                results.append(ToolMessage(tool_call_id=call_id, content=f"Error executing tool: {e}", name=name))
        else:
            results.append(ToolMessage(tool_call_id=call_id, content="Error: Tool not found.", name=name))
            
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
    # Safe Preference Memory (Hardened)
    if not _organic_memory or state.get("execution_mode") != "EXECUTE": 
        return state

    last = state["messages"][-1]
    if "Error:" in last.content and "restricted" in last.content:
        return state
        
    from app.specs import UNKNOWN_DOMAIN
    domain = state.get("creative_domain", UNKNOWN_DOMAIN)

    res = await _memory_rater.run(state["user_input"], "", domain=domain)
    for m in res.get("new", []):
        if m.get("importance", 0) >= 3:
            content = m["content"]
            scope = m.get("scope", "PROJECT").upper()
            
            # ROUTING LOGIC
            if scope == "GLOBAL" and _global_memory:
                 _global_memory.add_memory(content=content, source="user", scope="global")
                 logger.info(f"Saved GLOBAL preference: {content}")
            else:
                 # Default to Project
                 _organic_memory.add_memory(content=content, source="user", scope="project")
                 logger.info(f"Saved PROJECT memory for {domain}: {content}")
            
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

def build_graph(llms, store, rag, prefs, recent_turns, summary_trigger_chars, project_dir, organic_memory=None, global_memory=None, global_rag=None, knowledge_router=None):
    global _llms, _store, _rag, _global_rag, _prefs, _recent_turns, _summary_trigger_chars, _project_dir, _organic_memory, _global_memory, _controller, _tools, _research_gate, _inspiration_gate, _fact_synthesizer, _pattern_extractor, _memory_rater, _knowledge_router
    _llms, _store, _rag, _global_rag, _prefs, _recent_turns, _summary_trigger_chars, _project_dir, _organic_memory, _global_memory, _knowledge_router = llms, store, rag, global_rag, prefs, recent_turns, summary_trigger_chars, project_dir, organic_memory, global_memory, knowledge_router
    
    _controller = ControlDecision(llms)
    _research_gate = ResearchGate(llms)
    _inspiration_gate = InspirationGate(llms)
    _fact_synthesizer = FactSynthesizer(llms)
    _pattern_extractor = PatternExtractor(llms)
    _memory_rater = MemoryRater(llms)
    if not knowledge_router:
         from app.processors import KnowledgeRouter
         _knowledge_router = KnowledgeRouter(llms)
    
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
    g.add_conditional_edges("generate", lambda s: "run_tools" if getattr(s["messages"][-1], "tool_calls", None) else "qa_gate")
    g.add_edge("run_tools", "generate")
    g.add_edge("qa_gate", "store_answer")
    g.add_edge("store_answer", "persist")
    g.add_edge("persist", "rate_memory")
    g.add_edge("rate_memory", "summarize")
    g.add_edge("summarize", END)
    
    return g.compile()
