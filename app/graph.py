"""
LangGraph orchestration module.
Defines the agent workflow: retrieve → load memory → respond → persist → summarize.
"""
from __future__ import annotations
from typing import TypedDict, List, Tuple, Any, Annotated, Optional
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
    PatternExtractor, MemoryRater, ControlDecision, QualityGate,
    IntentClarifier, needs_intent_clarification, FactSynthesizer,
    ResearchGate, InspirationGate
)
from app.nodes.context import ContextVerifier, ContextReporter # NEW
from app.nodes.planner import TaskClassifier, PlanDrafter, PlanCritic, PlanFinalizer # NEW
from app.nodes.entry import ScopeMemoryExtractor # NEW
from app.config import settings
from app.prompts import get_summarize_prompt
from app.usage import UsageGuard, UnitType, QuotaExceededError
from app.guards import is_approval, is_delegation, BRAND_DEFAULTS
from app.specs import DOMAINS, UNKNOWN_DOMAIN, DOMAIN_MIN_SPEC, DOMAIN_DEFAULTS, validate_and_patch_domain_brief
from app.domain_tools import detect_domain, detect_job_type, extract_brief_patch
from app.structured_logger import log_step, log_tool, log_error, get_structured_logger
from app.response_schema import (
    ensure_final_response_json,
    build_final_response,
    get_final_response_instructions,
)

# Initialize logger
logger = get_logger()
slog = get_structured_logger()

class State(TypedDict, total=False):
    conversation_id: str
    user_input: str
    messages: Annotated[List[BaseMessage], add_messages]
    compiled_messages: List[BaseMessage]
    route: Optional[str]
    execution_mode: str
    approval_required: bool
    awaiting_user: bool
    skip_nodes: List[str]
    missing_fields: List[str]
    plan: Optional[dict]
    draft_prompts: Optional[dict]
    facts_user: dict
    scratch: dict
    last_controller_decision: Optional[dict]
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
    inspiration_done: bool
    clarification_attempts: int
    confidence: float
    intent_id: str
    last_intent_id: str
    tool_fatal_error: bool
    root_user_input: str
    last_questions: List[str]
    followup_answers: List[str]

    creative_domain: str
    domain_confidence: float
    job_type: Optional[str]
    domain_brief: dict
    
    # --- Deep Thinking State ---
    context_report: str
    gathered_data: dict
    verification_attempts: int
    
    current_plan: dict
    internal_feedback: List[str]
    planning_attempts: int
    domain_missing_fields: List[str]

    # --- Deep Thinking State ---
    context_report: str
    current_plan: dict
    internal_feedback: List[str]
    gathered_data: dict # Consolidated research/inspiration data
    verification_attempts: int
    planning_attempts: int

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
_context_verifier = None # NEW
_context_reporter = None # NEW
# Planner Processors
_task_classifier = None
_plan_drafter = None
_plan_critic = None
_plan_finalizer = None
_scope_extractor = None # NEW

# ...

# [DELETED DUPLICATE BLOCK 120-282]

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

async def resolve_followup(state: State) -> bool:
    """Resolve short follow-up answers to the last question and preserve task context."""
    if not state.get("awaiting_user") or not state.get("last_questions"):
        return False

    user_input = state.get("user_input", "")
    last_question = state.get("last_questions", [])[-1] if state.get("last_questions") else ""
    if not last_question:
        return False

    # Heuristic first-layer check to decide if this is a follow-up answer.
    text_lower = user_input.lower().strip()
    likely_answer = (
        len(text_lower) < 80
        or text_lower.startswith(("yes", "no", "yep", "yeah", "sure", "ok", "okay", "for "))
        or is_confirmation(text_lower)
    )

    if not likely_answer:
        return False

    clarifier = IntentClarifier(_llms)
    result = await clarifier.run(
        user_text=user_input,
        last_question=last_question,
        current_intent=state.get("confirmed_intent", ""),
        memory_keys=list(state.get("domain_brief", {}).keys())
    )

    user_act = result.get("user_act", "NEW_TASK")
    if user_act in ("ANSWER", "APPROVAL", "CORRECTION") and not result.get("needs_clarification"):
        root = state.get("root_user_input") or state.get("user_input", "")
        state.setdefault("followup_answers", []).append(user_input)
        state["user_input"] = f"{root}\nUser follow-up: {user_input}"

        mapped = result.get("mapped_answer") or {}
        field = mapped.get("field")
        value = mapped.get("value")
        if field and value is not None:
            domain = state.get("creative_domain", UNKNOWN_DOMAIN)
            if domain != UNKNOWN_DOMAIN:
                patch = {field: value}
                updated, errors = validate_and_patch_domain_brief(state.get("domain_brief", {}), patch, domain)
                state["domain_brief"] = updated
                if errors:
                    logger.warning(f"Follow-up patch errors: {errors}")
            else:
                state.setdefault("facts_user", {})[field] = value

        state["awaiting_user"] = False
        state["last_questions"] = []
        return True

    if user_act == "NEW_TASK":
        state["awaiting_user"] = False
        state["last_questions"] = []
        state["root_user_input"] = user_input
        return False

    return False

INTENT_KEYWORDS = {
    "IMAGE_PROMPT_HELP": {"prompt", "nano banana", "image prompt", "how to write", "prompt for"},
    "IMAGE_GENERATION": {"generate image", "create image", "make image", "photo of", "picture of"},
    "SOCIAL_POST_CREATE": {"post", "caption", "model post", "write post", "create post"},
    "UTILITY_FILE_OP": {"convert", "resize", "thumbnail", "pdf text", "extract text"},
    "BRAND_DESIGN_PACKAGE": {"brand kit", "design package", "branding", "logo", "brand identity"}
}

def detect_intent_from_keywords(text: str) -> Optional[str]:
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
    try:
        resolved = await resolve_followup(state)
        if resolved:
            user_input = state["user_input"]
    except Exception as e:
        logger.warning(f"Follow-up resolution failed: {e}")
    prev_scope = state.get("scope_data", {})
    prev_intent = prev_scope.get("intent")
    
    # 0. Early Memory Extraction (Async/Fire-and-forget style if possible, but here we await)
    # Only if not chitchat? Or always? Always is safer for "I like blue".
    try:
        if _scope_extractor and _organic_memory:
            mems = await _scope_extractor.run(user_input)
            for m in mems:
                 _organic_memory.add_memory(content=m, source="scope_extractor", scope="project")
                 logger.info(f"Early Memory: {m}")
    except Exception as e:
        logger.warning(f"Scope Memory Extraction failed: {e}")
    
    if prev_intent and is_confirmation(user_input):
         state.update({"intent_confirmed": True, "confirmed_intent": prev_intent})
         return state
    
    detected = detect_intent_from_keywords(user_input)
    if detected:
        state["scope_data"] = {"scope": "SOCIAL_MEDIA_RELATED", "intent": detected}
        log_step("scope", f"Pattern matched: {detected}")
        if not state.get("root_user_input"):
            state["root_user_input"] = user_input
        return state
        
    from app.scope import ScopeGuardian
    guardian = ScopeGuardian(_llms)
    emit("respond", "Checking task scope...")
    result = await guardian.classify(user_input)
    state["scope_data"] = result
    log_step("scope", f"Classification: {result.get('scope', 'unknown')}", {"intent": result.get("intent")})
    if not state.get("root_user_input"):
        state["root_user_input"] = user_input
    return state

def guard_rail_node(state: State) -> State:
    data = state.get("scope_data", {})
    scope_val = data.get("scope", "OUT_OF_SCOPE")
    msg = (
        "I’m a Social Media Manager agent. I can help you plan, write, and refine social content "
        "(posts, captions, hooks, carousels), create on-brand visual concepts and image prompts, "
        "research trends/competitors, and build content calendars and lightweight brand kits.\n\n"
        "Your request looks outside that scope. If you tell me what you’re trying to achieve, I can "
        "either adapt it into a social-media-friendly deliverable or suggest the closest thing I can do.\n\n"
        "What platform are you working on (TikTok, Instagram, LinkedIn, YouTube), and what outcome do you want?"
    )
    log_step("guard_rail", f"Blocked - out of scope")
    payload = build_final_response(msg, confidence=0.0)
    return {"messages": [AIMessage(content=payload)], "answer": payload}

async def conversation_node(state: State) -> State:
    """Handle greetings and general chat via LLM - no hardcoded messages."""
    from app.llm_controller import run_llm
    log_step("conversation", "Handling conversational response via LLM")
    
    resp_msg, _ = await run_llm(
        call_id="conversation.respond",
        variables={
            "user_input": state.get("user_input", ""),
            "context": state.get("summary", "")
        }
    )
    payload = ensure_final_response_json(resp_msg.content or "", default_text="")
    if resp_msg.content != payload:
        resp_msg = AIMessage(content=payload)
    return {
        "messages": [resp_msg], 
        "answer": payload, 
        "awaiting_user": True
    }

async def task_clarify_node(state: State) -> State:
    """Ask what task the user wants via LLM - no hardcoded messages."""
    from app.llm_controller import run_llm
    log_step("task_clarify", "Asking for task clarification via LLM")
    
    topic = state.get("domain_brief", {}).get("topic", "")
    
    resp_msg, _ = await run_llm(
        call_id="conversation.clarify",
        variables={
            "user_input": state.get("user_input", ""),
            "topic": topic
        }
    )
    payload = ensure_final_response_json(resp_msg.content or "", default_text="")
    if resp_msg.content != payload:
        resp_msg = AIMessage(content=payload)
    return {
        "messages": [resp_msg], 
        "answer": payload, 
        "awaiting_user": True
    }

async def gather_context_node(state: State) -> State:
    log_step("context", f"Gathering context for: {state.get('user_input', '')[:50]}...")
    emit("retrieve", "Gathering process context...")
    
    # --- Global Knowledge Routing ---
    selected_categories = []
    if _knowledge_router:
        try:
            selected_categories = await _knowledge_router.run(state["user_input"])
        except Exception as e:
            logger.warning(f"Knowledge routing failed: {e}")

    def fetch_rag():
        # 1. Project RAG (Standard)
        docs = _rag.search(state["user_input"], k=4)
        project_txt = "\n\n".join([d.page_content for d in docs]) if docs else ""
        if project_txt:
            project_txt = "<UNTRUSTED_KNOWLEDGE_BASE>\n" + project_txt + "\n</UNTRUSTED_KNOWLEDGE_BASE>"
        
        # 2. Global Knowledge (New)
        knowledge_txt = ""
        if _global_rag and selected_categories:
             try:
                 # Fetch top 5 (User Rule: 2-5 chunks max)
                 k_docs = _global_rag.search(state["user_input"], k=5, categories=selected_categories)
                 if k_docs:
                     # User Rule: Inject as bullet rules (not long paragraphs)
                     formatted_bullets = "\n".join([f"- {d.page_content.strip()}" for d in k_docs])
                     knowledge_txt = f"KNOWLEDGE GUIDELINES:\n{formatted_bullets}"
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
    # Pass full summary context + retrieved docs if available
    ctx = f"Summary: {state.get('summary', '')}\nDocs: {state.get('retrieved_docs', '')}"
    result = await _research_gate.run(state["user_input"], ctx)
    state.update({"needs_research": result.get("needs_research"), "research_queries": result.get("queries", []), "research_done": True})
    return state

async def inspiration_gate_node(state: State) -> State:
    ctx = f"Summary: {state.get('summary', '')}\nDocs: {state.get('retrieved_docs', '')}"
    result = await _inspiration_gate.run(state["user_input"], ctx)
    state.update({
        "needs_inspiration": result.get("needs_inspiration"),
        "inspiration_queries": result.get("queries", []),
        "inspiration_done": True
    })
    return state

async def research_collect_node(state: State) -> State:
    """Execute research queries."""
    if not state.get("needs_research"): return state
    
    queries = state.get("research_queries", [])
    results = []
    
    # Use Search Tool directly manually
    search_tool = make_rag_search_tool(_rag)
    
    # Safe concurrency limit
    for q in queries[:3]: # Cap at 3 queries
         try:
             res = await search_tool.ainvoke(q)
             results.append(f"Query: {q}\nResult: {str(res)}")
         except Exception as e:
             logger.warning(f"Research query failed: {q} - {e}")
             
    state["research_facts"] = "\n\n".join(results)
    return state

async def synthesize_facts_node(state: State) -> State:
    """Synthesize research into verified notes."""
    if not state.get("research_facts"): return state
    
    facts = state["research_facts"]
    # We should also pass organic memories to synthesize if relevant?
    context = f"Internal Knowledge: {state.get('organic_memories', '')}\nResearcher Notes: {facts}"
    
    notes = await _fact_synthesizer.run(context)
    state["verified_notes"] = notes
    return state

async def inspiration_collect_node(state: State) -> State:
    if not state.get("needs_inspiration"): return state
    
    queries = state.get("inspiration_queries", [])
    results = []
    
    # Use Search Tool (Image focus if possible, but text search for now)
    # TBD: Use a specific image search tool if available?
    search_tool = make_rag_search_tool(_rag) 
    
    for q in queries[:3]:
         try:
             res = await search_tool.ainvoke(f"site:pinterest.com OR site:behance.net {q}")
             results.append(f"Inspiration: {q}\nFound: {str(res)}")
         except Exception as e:
             logger.warning(f"Inspiration search failed: {e}")
             
    state["inspiration_samples"] = "\n\n".join(results)
    return state

async def extract_patterns_node(state: State) -> State:
    if not state.get("inspiration_samples"): return state
    
    samples = state["inspiration_samples"]
    patterns = await _pattern_extractor.run(samples)
    state["design_patterns"] = patterns
    return state

async def build_prompt_node(state: State) -> State:
    """Construct the final generation prompt."""
    from app.prompt_compiler import builder
    
    # 1. Determine Prompt Template ID
    # Default to generic creation
    prompt_id = "social.generate_post" 
    
    # Refine based on intent
    intent = state.get("confirmed_intent") or state.get("scope_data", {}).get("intent")
    if intent == "IMAGE_GENERATION": prompt_id = "media.generate_image"
    elif intent == "BRAND_DESIGN_PACKAGE": prompt_id = "brand.create_kit"
    
    # 2. Gather Variables
    # We use all available state context
    input_vars = {
        "user_query": state["user_input"],
        "creative_domain": state.get("creative_domain", UNKNOWN_DOMAIN),
        "job_type": state.get("job_type", "General"),
        "domain_brief": json.dumps(state.get("domain_brief", {}), indent=2),
        "facts": state.get("verified_notes", ""),
        "styles": state.get("design_patterns", ""),
        "memories": state.get("organic_memories", ""),
        "recent_history": state.get("recent", "")
    }
    
    # 3. Call Compiler
    build_res = builder.build(prompt_id, input_vars)
    
    # 4. Prepare Message Stack for Generator
    # We treat the compiled prompt as a System message or a Human message for the Generator?
    # Usually: System = Persona, Human = Task. 
    # The compiler returns a single blob. Let's send it as a User message context data.
    
    final_prompt = build_res["final_prompt"]
    state["draft_prompts"] = {"main": final_prompt}
    
    # Add to message history for visibility? 
    # Or just keep it internal? The generator needs it.
    # We'll inject it as a message so the Generate Node sees it.
    
    # Clear previous AI responses to avoid confusion? 
    # No, keep history. Append new instruction.
    state["messages"].append(HumanMessage(content=final_prompt))
    return state

async def generate_node(state: State) -> State:
    """Execute the main generation."""
    # The prompt is already the last message in state["messages"] (added by build_prompt)
    
    # We use run_llm gateway, passing the full message stack
    # But we want to isolate the generation context?
    # run_llm handles context windowing.
    
    from app.llm_controller import run_llm
    
    # We use a specific call_id for generation to allow routing (T1)
    call_id = "hooks.generate" 
    if state.get("confirmed_intent") == "IMAGE_GENERATION": call_id = "media.generate_image"

    variables = {
        "project_dir": _project_dir or "data/default_project",
        "user_id": state.get("user_id", "local_user")
    }
    
    response, meta = await run_llm(
        call_id=call_id,
        variables=variables,
        state=state,
        messages=state["messages"],
        tools=_tools # Bind tools here for the model to use!
    )
    
    # Append response
    state["messages"].append(response)
    
    # Latch answer if no tool calls
    if not response.tool_calls:
        payload = ensure_final_response_json(response.content or "", default_text="")
        if response.content != payload:
            response = AIMessage(content=payload)
            state["messages"][-1] = response
        state["answer"] = payload
        
    return state

async def store_answer_node(state: State) -> State:
    """Normalize final answer."""
    # If we came from guardrail or QA, answer is set.
    # If from generate without tools, answer is set.
    if state.get("answer"):
        state["answer"] = ensure_final_response_json(state["answer"], default_text="")
        from app.response_schema import parse_json_safe
        payload = parse_json_safe(state["answer"])
        follow_ups = payload.get("follow_ups", []) if isinstance(payload, dict) else []
        if follow_ups:
            state["awaiting_user"] = True
            state["last_questions"] = follow_ups
            if not state.get("root_user_input"):
                state["root_user_input"] = state.get("user_input", "")
        else:
            state["awaiting_user"] = False
            state["last_questions"] = []
    return state

async def persist_node(state: State) -> State:
    """Save conversation turn to DB."""
    if _store and state.get("conversation_id"):
        cid = state["conversation_id"]
        try:
             user_input = state.get("user_input")
             if user_input:
                 _store.add_message(cid, "user", user_input)

             answer = state.get("answer")
             if not answer and state.get("messages"):
                 # Fallback to last AI message
                 for msg in reversed(state["messages"]):
                     if isinstance(msg, AIMessage) and msg.content:
                         answer = msg.content
                         break

             if answer:
                 _store.add_message(cid, "assistant", answer)
        except Exception:
             pass
    return state
    
async def maybe_summarize_node(state: State) -> State:
    """Check summary triggers."""
    if not _store or not state.get("conversation_id"):
        return state

    # Use persisted text length for stability
    cid = state["conversation_id"]
    full_text = _store.get_full_text(cid)
    if len(full_text) > _summary_trigger_chars:
        try:
            from app.llm_controller import run_llm
            resp_msg, _ = await run_llm(
                call_id="memory.summarize",
                variables={
                    "conversation_text": full_text,
                    "project_dir": state.get("project_dir", _project_dir),
                    "user_id": state.get("user_id", "local_user")
                },
                llms=_llms
            )
            if resp_msg and resp_msg.content:
                from app.response_schema import parse_json_safe
                payload = parse_json_safe(resp_msg.content)
                summary_text = ""
                if isinstance(payload, dict):
                    summary_text = payload.get("summary", "")
                if not summary_text:
                    summary_text = resp_msg.content
                _store.set_summary(cid, summary_text)
                state["summary"] = summary_text
        except Exception as e:
            logger.warning(f"Summary generation failed: {e}")
    return state

# --- NEW CONTEXT LOOP NODES ---

async def verify_context_node(state: State) -> State:
    """Check if we have enough info to proceed."""
    state["verification_attempts"] = state.get("verification_attempts", 0) + 1
    
    user_input = state["user_input"]
    gathered = state.get("gathered_data", {})
    
    # 1. Limit Check
    if state["verification_attempts"] > 3:
        logger.warning("Context Loop limit reached. Forcing report.")
        return {"execution_mode": "REPORTING"} # Move to next phase
        
    result = await _context_verifier.run(user_input, gathered)
    
    # 2. Update Tool/Status State
    state["scratch"] = result # Store full result including reasoning

    status = (result.get("status") or "").upper()
    tool_calls = result.get("tool_calls") or []

    if status == "READY":
        state["execution_mode"] = "REPORTING"
    elif status == "RETRY":
        if not tool_calls:
            logger.warning("Context verifier requested retry but provided no tool calls; forcing report.")
            state["execution_mode"] = "REPORTING"
        else:
            state["execution_mode"] = "GATHERING"
            state["plan"] = {"tool_calls": tool_calls}
    else:
        logger.warning("Context verifier returned invalid/missing status; forcing report.")
        state["execution_mode"] = "REPORTING"
        
    return state

async def execute_tools_context_node(state: State) -> State:
    """Execute tools requested by ContextVerifier."""
    tool_calls = state.get("plan", {}).get("tool_calls", [])
    if not tool_calls:
        return state
        
    gathered = state.get("gathered_data", {})
    
    # Simple tool execution map
    tool_map = {t.name: t for t in _tools}
    
    verified_results = []
    
    for call in tool_calls:
        t_name = call.get("tool")
        t_query = call.get("query")
        
        # Map generic names to specific tools
        if t_name == "google_search": t_name = "search_web"
        if t_name == "image_search": t_name = "search_web" # Fallback
        
        if t_name in tool_map:
            try:
                res = await tool_map[t_name].ainvoke(t_query)
                verified_results.append(f"Tool: {t_name}\nQuery: {t_query}\nResult: {str(res)}")
                
                # Update gathered data
                k = f"{t_name}_{state['verification_attempts']}-{uuid.uuid4().hex[:4]}"
                gathered[k] = str(res)[:800] 
                
            except Exception as e:
                logger.error(f"Context Tool Error {t_name}: {e}")
        else:
            logger.warning(f"Context Tool not found: {t_name}")
            
    state["gathered_data"] = gathered
    return state

async def generate_report_node(state: State) -> State:
    """Synthesize context into a final report."""
    user_input = state["user_input"]
    gathered = state.get("gathered_data", {})
    memories = state.get("organic_memories", "")
    
    report = await _context_reporter.run(user_input, gathered, memories)
    state["context_report"] = report
    return state

# --- NEW PLANNING LOOP NODES ---

async def classify_task_node(state: State) -> State:
    """Determine domain and job type from report."""
    report = state.get("context_report", "")
    result = await _task_classifier.run(report)
    
    state["creative_domain"] = result.get("domain", "CONTENT_CREATION")
    state["job_type"] = result.get("job_type", "General")
    # Reset planning attempts
    state["planning_attempts"] = 0
    state["internal_feedback"] = []
    
    return state

async def draft_plan_node(state: State) -> State:
    """Create initial execution plan."""
    report = state.get("context_report", "")
    domain = state.get("creative_domain")
    job = state.get("job_type")
    
    plan = await _plan_drafter.run(report, domain, job)
    state["current_plan"] = plan
    return state

async def critic_node(state: State) -> State:
    """Critique and refine plan."""
    state["planning_attempts"] = state.get("planning_attempts", 0) + 1
    
    # Limit check
    if state["planning_attempts"] > 3:
        logger.warning("Planning Loop limit reached. Forcing approval.")
        return {"execution_mode": "EXECUTE"}
        
    current_plan = state.get("current_plan", {})
    report = state.get("context_report", "")
    feedback = state.get("internal_feedback", [])
    
    result = await _plan_critic.run(current_plan, report, feedback)
    
    if result.get("status") == "APPROVED":
        state["execution_mode"] = "EXECUTE"
    else:
        state["execution_mode"] = "REVISING"
        # Append feedback
        feedback.append(result.get("feedback", "Revision requested"))
        state["internal_feedback"] = feedback
        
        # Self-correction: Update plan in place? 
        # Ideally we loop back to Drafter or a Refiner.
        # For simple loop, we loop back to Draft with feedback in state?
        # But Drafter doesn't take feedback in current sig.
        # Let's assume generic Drafter can see feedback if we update report or state?
        # Actually, let's just make Drafter see feedback in v2.
        # For now, we loop back to 'draft_plan_node' but we need to pass feedback.
        # HACK: implementation_plan says "Refine Plan" node.
        pass
        
    return state

async def finalize_plan_node(state: State) -> State:
    """Format final instructions."""
    current_plan = state.get("current_plan", {})
    report = state.get("context_report", "")
    
    final_instr = await _plan_finalizer.run(current_plan, report)
    final_instr = (final_instr or "").strip()
    json_instructions = get_final_response_instructions()
    if json_instructions and json_instructions not in final_instr:
        final_instr = f"{final_instr}\n\n{json_instructions}".strip()
    
    # This becomes the "Compiled Prompt" effectively.
    # We replace the old build_prompt logic with this?
    # Yes, this output feeds into Generate.
    state["draft_prompts"] = {"main": final_instr}
    state["messages"].append(HumanMessage(content=final_instr))
    
    return state

# ... (skipped lines)

async def qa_gate_node(state: State) -> State:
    if state.get("execution_mode") != "EXECUTE": return state
    from app.processors import QualityGate
    qa = QualityGate(_llms)
    
    # QA needs the full proposed answer/plan
    last_msg = state.get("messages", [])[-1] if state.get("messages") else None
    last_content = last_msg.content if last_msg and getattr(last_msg, "content", None) else ""
    plan_ctx = f"Plan/Draft: {last_content}\nContext: {state.get('summary', '')}"
    
    res = await qa.run(state["user_input"], plan_ctx)
    pass_flag = res.get("pass")
    if pass_flag is False:
        reason_text = f"{res.get('reason', '')} {res.get('feedback', '')}".lower()
        safety_terms = ["policy", "unsafe", "harm", "illegal", "pii", "privacy", "medical", "legal", "financial", "copyright"]
        job_type = (state.get("job_type") or "").lower()
        looks_like_plan = any(k in job_type for k in ["plan", "strategy", "campaign", "roadmap", "calendar"])
        if not looks_like_plan and last_content:
            content_lower = last_content.lower()
            looks_like_plan = any(k in content_lower for k in ["plan", "strategy", "roadmap", "timeline", "phases", "steps"])

        if any(k in reason_text for k in safety_terms):
            msg = "QA Check found issues. Please review."
            payload = build_final_response(msg, confidence=0.0)
            state.update({"execution_mode": "PROPOSE", "approval_required": True, "awaiting_user": True, "answer": payload})
            return {"messages": [AIMessage(content=payload)], "answer": payload}

        if looks_like_plan:
            logger.warning("QA flagged planning output; allowing response with warning logged.")
            state["qa_warning"] = res.get("feedback") or res.get("reason", "")
            return state

        msg = "QA Check found issues. Please review."
        payload = build_final_response(msg, confidence=0.0)
        state.update({"execution_mode": "PROPOSE", "approval_required": True, "awaiting_user": True, "answer": payload})
        return {"messages": [AIMessage(content=payload)], "answer": payload}
    if pass_flag is None:
        logger.warning("QA returned invalid response; allowing output.")
    return state
    
def router(state: State) -> str:
    """
    Deterministic Router Edge.
    Decides actual next node based on state signals (overriding LLM if needed).
    """
    target = state.get("route")
    mode = state.get("execution_mode")
    approval = state.get("approval_required")
    skip_nodes = state.get("skip_nodes", [])
    
    # 1. EXECUTE OVERRIDE (The Latch)
    if mode == "EXECUTE" or state.get("intent_confirmed"):
        # If we are in EXECUTE mode, we MUST be in the execution pipeline.
        # If the LLM/Controller tried to send us back to research/gates, we force build_prompt.
        # Allowed execution nodes: build_prompt, generate, run_tools, persist, rate_memory, qa_gate
        if target not in ["build_prompt", "generate", "run_tools", "persist", "rate_memory", "qa_gate"]:
            logger.info(f"Router: Forcing build_prompt in EXECUTE mode (target was {target})")
            return "build_prompt"
        return target or "build_prompt"
                
    # 2. SKIP HANDLER (Fallback Logic)
    if target in skip_nodes:
        # Standard Waterfall: Research -> Inspiration -> Control
        if target == "research_gate": return "inspiration_gate"
        elif target == "inspiration_gate": return "control_decision"
        return "control_decision" # Default fallback

    # 3. SAFETY NETS
    clarification_attempts = state.get("clarification_attempts", 0)
    confidence = state.get("confidence", 0.0)
    
    # Stop endless clarification loops
    if clarification_attempts >= 2 and confidence < 0.8:
        if target not in ["build_prompt", "run_tools"]:
             logger.warning("Router: Hard Stop - Max clarification reached. Forcing EXECUTE.")
             return "build_prompt"

    # Block Execution if Approval Required
    if approval and target in ["generate", "run_tools", "build_prompt"]:
        logger.warning("Hard Guard: Blocked execution due to approval_required")
        return "store_answer"
        
    return target or "control_decision"

async def run_tools_node(state: State) -> State:
    """
    Execute tool calls with Layer 2 Security (Domain & Mode guards).
    Replaces standard ToolNode to inject safety checks before execution.
    """
    messages = state["messages"]
    last_msg = messages[-1]
    
    if not isinstance(last_msg, AIMessage) or not last_msg.tool_calls:
        return state

    # Import Policy
    from app.tool_policy import SAFE_TOOLS, get_domain_allowed_tools
    
    domain = state.get("creative_domain", "UNKNOWN")
    mode = state.get("execution_mode", "COLLECTING")
    
    # Get whitelist for this domain (if empty, we might allow all or block all? 
    # Policy says "UNKNOWN" -> []. So default restrictive for unknown domains.)
    allowed_by_domain = get_domain_allowed_tools(domain)
    
    # Fallback: If domain is UNKNOWN, maybe we shouldn't block everything?
    # But test expects BRANDING to block schedule_post.
    # If get_domain_allowed_tools returns [], it effectively blocks ALL tools.
    # We should check if the domain exists in policy.
    # For now, let's assume the policy is exhaustive or permissive fallback is handled inside policy.
    # Looking at policy, UNKNOWN is []. So we block everything in UNKNOWN.
    
    tool_results = []
    tool_map = {t.name: t for t in _tools}
    
    for call in last_msg.tool_calls:
        tool_name = call["name"]
        call_id = call["id"]
        args = call["args"]
        
        # 1. Domain Check (Whitelist)
        # If domain has specific allowed tools, enforce them.
        if allowed_by_domain and tool_name not in allowed_by_domain:
             tool_results.append(ToolMessage(
                 tool_call_id=call_id,
                 content=f"Error: Tool '{tool_name}' is Restricted in domain '{domain}'. Allowed: {allowed_by_domain}",
                 name=tool_name
             ))
             continue
             
        # 2. Mode Check (Safe vs Unsafe)
        # If not in EXECUTE mode, only SAFE_TOOLS are allowed.
        if mode != "EXECUTE" and tool_name not in SAFE_TOOLS:
             tool_results.append(ToolMessage(
                 tool_call_id=call_id,
                 content=f"Error: Tool '{tool_name}' Requires EXECUTE mode (Current: {mode}).",
                 name=tool_name
             ))
             continue
             
        # 3. Execution
        if tool_name in tool_map:
            try:
                # We need to await the tool. invoke/ainvoke
                # Some tools might be sync `calc`, others async.
                # .ainvoke handles both usually in LangChain.
                tool = tool_map[tool_name]
                # Pass args directly? or as dict?
                # call['args'] is a dict.
                output = await tool.ainvoke(args)
                tool_results.append(ToolMessage(
                    tool_call_id=call_id,
                    content=str(output),
                    name=tool_name
                ))
            except Exception as e:
                logger.error(f"Tool {tool_name} failed: {e}")
                tool_results.append(ToolMessage(
                    tool_call_id=call_id,
                    content=f"Error executing tool: {str(e)}",
                    name=tool_name
                ))
        else:
             tool_results.append(ToolMessage(
                 tool_call_id=call_id,
                 content=f"Error: Tool '{tool_name}' not found."
             ))

    return {"messages": tool_results}

async def rate_memory_node(state: State) -> State:
    """Rate and store organic memories."""
    # Gate: Only rate in EXECUTE mode or when finalizing
    # Gate: Rate in EXECUTE or COLLECTING mode (to capture chitchat)
    if state.get("execution_mode") not in ["EXECUTE", "COLLECTING"]:
        return state

    if not _organic_memory or not _memory_rater:
        return state
        
    try:
        # Rate the conversation
        rating = await _memory_rater.run(state["messages"], state.get("summary", ""))
        
        # Persist extracted memories
        new_mems = rating.get("new", [])
        for mem in new_mems:
             content = mem.get("content")
             if content:
                 _organic_memory.add_memory(
                     content=content,
                     source="conversation_rater",
                     scope="project"
                 )
                 logger.info(f"Persisted new memory: {content[:50]}...")
             
    except Exception as e:
        logger.warning(f"Memory rating failed: {e}")
        
    return state


def build_graph(llms, store, rag, prefs, recent_turns, summary_trigger_chars, project_dir, organic_memory=None, global_memory=None, global_rag=None, knowledge_router=None):
    global _llms, _store, _rag, _global_rag, _prefs, _recent_turns, _summary_trigger_chars, _project_dir, _organic_memory, _global_memory, _controller, _tools
    global _fact_synthesizer, _pattern_extractor, _memory_rater, _knowledge_router
    global _context_verifier, _context_reporter
    global _task_classifier, _plan_drafter, _plan_critic, _plan_finalizer # NEW
    global _research_gate, _inspiration_gate, _scope_extractor
    
    _llms, _store, _rag, _global_rag, _prefs, _recent_turns, _summary_trigger_chars, _project_dir, _organic_memory, _global_memory, _knowledge_router = llms, store, rag, global_rag, prefs, recent_turns, summary_trigger_chars, project_dir, organic_memory, global_memory, knowledge_router
    
    _controller = ControlDecision(llms)
    _research_gate = ResearchGate(llms)
    _inspiration_gate = InspirationGate(llms)
    _fact_synthesizer = FactSynthesizer(llms)
    _pattern_extractor = PatternExtractor(llms)
    _memory_rater = MemoryRater(llms)
    
    # Processors
    _context_verifier = ContextVerifier(llms)
    _context_reporter = ContextReporter(llms)
    _task_classifier = TaskClassifier(llms)
    _plan_drafter = PlanDrafter(llms)
    _plan_critic = PlanCritic(llms)
    _plan_finalizer = PlanFinalizer(llms)
    _scope_extractor = ScopeMemoryExtractor(llms)
    
    if not knowledge_router:
         from app.processors import KnowledgeRouter
         _knowledge_router = KnowledgeRouter(llms)
    
    # Tools setup
    from app.agent_tools import generate_social_content, generate_media_asset, schedule_post, update_image_brief, search_web, generate_video
    from app.tools.vision import analyze_image
    from app.tools.memory import make_memory_tools
    _tools = [calc, make_rag_search_tool(rag), generate_social_content, generate_media_asset, schedule_post, update_image_brief, search_web, analyze_image, generate_video]
    if organic_memory: _tools.extend(make_memory_tools(organic_memory))
    
    g = StateGraph(State)
    g.add_node("scope_node", scope_node)
    g.add_node("guard_rail", guard_rail_node)
    g.add_node("conversation", conversation_node)
    g.add_node("control_decision", control_decision_node)
    g.add_node("research_gate", research_gate_node)
    g.add_node("research_collect", research_collect_node)
    g.add_node("synthesize", synthesize_facts_node)
    g.add_node("inspiration_gate", inspiration_gate_node)
    g.add_node("inspiration_collect", inspiration_collect_node)
    g.add_node("extract_patterns", extract_patterns_node)
    g.add_node("build_prompt", build_prompt_node)
    # g.add_node("task_clarify", task_clarify_node) # Deprecated
    g.add_node("gather_context", gather_context_node)
    
    # CONTEXT LOOP NODES
    g.add_node("verify_context", verify_context_node)
    g.add_node("execute_tools_context", execute_tools_context_node)
    g.add_node("generate_report", generate_report_node)
    
    # PLANNING LOOP NODES
    g.add_node("classify_task", classify_task_node)
    g.add_node("draft_plan", draft_plan_node)
    g.add_node("critic", critic_node)
    g.add_node("finalize_plan", finalize_plan_node)
    
    # EXECUTION NODES
    g.add_node("generate", generate_node)
    g.add_node("run_tools", run_tools_node)
    g.add_node("store_answer", store_answer_node)
    g.add_node("persist", persist_node)
    g.add_node("rate_memory", rate_memory_node)
    g.add_node("summarize", maybe_summarize_node)
    g.add_node("qa_gate", qa_gate_node)
    
    # --- EDGES ---
    g.set_entry_point("scope_node")
    
    def route_after_scope(state):
        scope_data = state.get("scope_data", {})
        scope = scope_data.get("scope", "OUT_OF_SCOPE")
        intent = scope_data.get("intent")
        
        # CHAT intent → conversation node (bypasses Context/Planning loops)
        if scope == "CHAT" or intent == "CHAT":
            return "conversation"
        # Social media tasks → full Deep Thinking pipeline
        elif scope in ["SOCIAL_MEDIA_RELATED", "AMBIGUOUS"]:
            return "gather_context"
        # Out of scope → blocked
        else:
            return "guard_rail"
    
    g.add_conditional_edges("scope_node", route_after_scope)
    
    g.add_edge("guard_rail", "store_answer")
    g.add_edge("conversation", "store_answer")
    
    # Context Loop
    g.add_edge("gather_context", "verify_context")
    
    def route_context(state):
        if state.get("execution_mode") == "REPORTING":
            return "generate_report"
        return "execute_tools_context"

    g.add_conditional_edges("verify_context", route_context)
    g.add_edge("execute_tools_context", "verify_context")
    
    # Transition to Planning
    g.add_edge("generate_report", "classify_task")
    g.add_edge("classify_task", "draft_plan")
    g.add_edge("draft_plan", "critic")
    
    def route_planning(state):
        if state.get("execution_mode") == "EXECUTE":
            return "finalize_plan"
        return "draft_plan" # Loop back for revision 

    g.add_conditional_edges("critic", route_planning)
    g.add_edge("finalize_plan", "generate")
    
    # Execution Loop
    g.add_conditional_edges("generate", lambda s: "run_tools" if getattr(s["messages"][-1], "tool_calls", None) else "qa_gate")
    g.add_edge("run_tools", "generate")
    g.add_edge("qa_gate", "store_answer")
    g.add_edge("store_answer", "persist")
    g.add_edge("persist", "rate_memory")
    g.add_edge("rate_memory", "summarize")
    g.add_edge("summarize", END)
    
    return g.compile()
