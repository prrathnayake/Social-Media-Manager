from typing import Dict, Any, Tuple, List
import os
import json
import hashlib
import time
from datetime import datetime

from app.prompt_compiler import builder
from app.memory_resolver import resolver
from app.logger import get_logger
from app.usage import UsageGuard, UnitType, QuotaExceededError
from app.config import settings
from app.llms import build_llms, select_model
from langchain_core.messages import SystemMessage, AIMessage, BaseMessage
from app.structured_logger import log_llm, log_llm_done, log_error
from app.response_schema import (
    parse_json_safe,
    is_user_facing_call,
    build_final_response,
)

logger = get_logger()

# Global LLM instance
_llms = None

def get_llms():
    global _llms
    if _llms is None:
        _llms = build_llms(settings)
    return _llms

# Audit Log Path
GATEWAY_LOG_PATH = "data/llm_gateway.log"

def _log_call(call_id: str, prompt: str, response: str, meta: Dict[str, Any]):
    """Log LLM call for auditing with production safeguards."""
    from app.security import audit_log
    
    # 1. Truncate payloads for performance and security
    MAX_LOG_SIZE = 8192 # 8KB cap
    
    def _truncate(text: str) -> str:
        if not text: return ""
        if len(text) > MAX_LOG_SIZE:
            return text[:MAX_LOG_SIZE] + "... [TRUNCATED]"
        return text

    # 2. Scrub metadata
    safe_meta = audit_log._scrub(meta)
    
    # 3. Handle Payloads (Opt-in)
    prompt_payload = _truncate(prompt) if settings.log_llm_payloads else "[PAYLOAD_LOGGING_DISABLED]"
    response_payload = _truncate(response) if settings.log_llm_payloads else "[PAYLOAD_LOGGING_DISABLED]"
    
    if "variables_used" in safe_meta and isinstance(safe_meta["variables_used"], dict):
         safe_meta["variables_used"] = audit_log._scrub(safe_meta["variables_used"])

    entry = {
        "timestamp": datetime.now().isoformat(),
        "call_id": call_id,
        "prompt_hash": hashlib.md5(prompt.encode()).hexdigest()[:12],
        "raw_prompt": prompt_payload,
        "response_full": response_payload,
        "tokens_est": len(prompt) // 4,
        "meta": safe_meta
    }
    
    os.makedirs(os.path.dirname(GATEWAY_LOG_PATH), exist_ok=True)
    with open(GATEWAY_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

# Global Cache for T0 calls (simple dict for now, could be Redis later)
_t0_cache = {}

async def run_llm(
    call_id: str, 
    variables: Dict[str, Any], 
    state: Dict[str, Any] = None,
    messages: List[BaseMessage] = None,
    packet: Dict[str, Any] = None,
    tools: List[Any] = None,
    llms: Any = None,
    bypass_cache: bool = False
) -> Tuple[BaseMessage, Dict[str, Any]]:
    """
    Single Entry Point for all LLM calls.
    Handles: Usage Quotas, Model Routing, Caching, Resilience, and Logging.
    """
    if state is None: state = {}
    logger.info(f"run_llm called for {call_id}")
    
    # --- 1. USAGE GUARD CHECK ---
    unit_map = {
        "agent.system": UnitType.CHAT_TURN,
        "hooks.generate": UnitType.COMPONENT_GEN,
        "pipeline.research_gate": UnitType.UTILITY_CALL,
        "pipeline.synthesize": UnitType.UTILITY_CALL,
        "pipeline.patterns": UnitType.UTILITY_CALL,
        "memory.extract": UnitType.UTILITY_CALL,
        "pipeline.qa": UnitType.UTILITY_CALL,
        "intent.clarify": UnitType.UTILITY_CALL,
        "guard.scope": UnitType.UTILITY_CALL
    }
    unit = unit_map.get(call_id, UnitType.UTILITY_CALL)
    project_dir = variables.get("project_dir", state.get("project_dir", settings.data_dir))
    user_id = variables.get("user_id", state.get("user_id", "local_user"))
    
    guard = UsageGuard(project_dir, user_id) 
    try:
        guard.check_limit(unit)
    except QuotaExceededError as e:
        logger.warning(f"Usage blocked: {e}")
        msg = f"Limit Reached: {e}"
        if is_user_facing_call(call_id):
            content = build_final_response(msg, confidence=0.0)
        else:
            content = json.dumps({"error": msg, "blocked": True, "call_id": call_id})
        return AIMessage(content=content), {"blocked": True}
    
    # --- 2. PREPARE REQUEST ---
    spec = builder.registry.get(call_id)
    query = variables.get("user_query", variables.get("user_input", ""))
    
    # Resolve Memory
    memory_vars = resolver.resolve(query, state, spec)
    final_vars = memory_vars.copy()
    final_vars.update(variables)
    
    # Auto-extract missing required variables from state
    if state:
        for var in spec.required_vars:
            if var not in final_vars and var in state:
                final_vars[var] = state[var]
        # Common convenience mappings
        if "creative_domain_lower" not in final_vars and "creative_domain" in state:
            final_vars["creative_domain_lower"] = state["creative_domain"].lower()
        if "prompt_state_lower" not in final_vars and "prompt_state" in state:
            final_vars["prompt_state_lower"] = state["prompt_state"].lower()
        if "recent_messages" not in final_vars and "messages" in state:
             final_vars["recent_messages"] = "\n".join([f"{m.type}: {m.content}" for m in state["messages"][-5:]])
    
    # Build Prompt
    build_result = builder.build(call_id, final_vars)
    prompt_text = build_result["final_prompt"]
    meta = build_result.get("meta", {})
    meta["memory_ids_used"] = memory_vars.get("_meta_memory_ids", [])
    meta["call_id"] = call_id

    # Mock Mode
    if settings.llm_mock_mode:
        response_text = _mock_model_execution(prompt_text, call_id, final_vars)
        return AIMessage(content=response_text), meta

    # --- 3. MODEL SELECTION & CACHING ---
    if llms is None:
        llms = get_llms()
        
    from app.llms import ModelRouter
    from app.model_policy import ModelPolicy, LLMTier
    
    if not packet: packet = {"user_message": query}
    
    # Route Logic
    # We need a singleton or passed-in router to track turn budget.
    # For now, we instantiate per call (stateless budget check) OR use global if we had session context.
    # Since run_llm is stateless, we will use a fresh router but rely on passed-in state for accounting if needed.
    # (Future: Pass ModelRouter in 'state' or 'llms' wrapper)
    router = ModelRouter(llms) 
    
    tier = ModelPolicy.get_tier(call_id)
    
    # CACHE CHECK (T0 Only)
    cache_key = None
    if ModelPolicy.should_cache(tier) and not bypass_cache:
        prompt_hash = hashlib.md5(prompt_text.encode()).hexdigest()
        cache_key = f"{call_id}:{prompt_hash}"
        if cache_key in _t0_cache:
            logger.info(f"CACHE HIT for {call_id}")
            return AIMessage(content=_t0_cache[cache_key]), meta

    # Select Executable Model
    llm_instance = router.select_model(call_id, packet)
    executable = llm_instance.llm
    
    # Tools Binding (Layer 1 Gateway)
    final_tools = []
    from app.specs import UNKNOWN_DOMAIN
    from app.tool_policy import SAFE_TOOLS, get_domain_allowed_tools, ToolPolicy
    
    creative_domain = state.get("creative_domain", UNKNOWN_DOMAIN)
    execution_mode = state.get("execution_mode", "COLLECTING")
    
    if tools and not call_id.startswith("controller"):
        # Simplify tool logic reuse from before
        if execution_mode != "EXECUTE" or creative_domain == UNKNOWN_DOMAIN:
            allowed_set = set(SAFE_TOOLS)
        else:
            allowed_set = set(SAFE_TOOLS)
            allowed_set.update(get_domain_allowed_tools(creative_domain))
        
        # Layer 1 Hardening: If critical fields are missing, block unsafe tools
        if state.get("domain_missing_fields"):
            allowed_set = set(SAFE_TOOLS)
        
        user_tier = state.get("user_tier", "pro")
        for t in tools:
            name = getattr(t, "name", None) or getattr(t, "__name__", str(t))
            if name in allowed_set and ToolPolicy.allow(name, user_tier):
                final_tools.append(t)
        
        if final_tools:
            executable = executable.bind_tools(final_tools)

    # --- 4. EXECUTION WITH RETRY ---
    from app.utils.resilience import safe_llm_invoke
    input_msgs = messages if messages else [SystemMessage(content=prompt_text)]
    
    # Log LLM Request
    model_name = getattr(llm_instance.llm, 'model_name', str(tier))
    log_llm(call_id, prompt_text, final_vars, tier.name, model_name)
    
    # Retry Loop for Contract Violation
    contract = ModelPolicy.get_contract(call_id)
    max_retries = 1
    start_time = time.time()
    
    for attempt in range(max_retries + 1):
        try:
            response_msg = await safe_llm_invoke(executable, input_msgs)
            
            # Contract Verification
            if contract == "json" and response_msg.content:
                parsed = parse_json_safe(response_msg.content)
                if parsed is None:
                    if attempt < max_retries:
                        logger.warning(f"JSON Contract Violation ({call_id}). Retrying...")
                        continue # Retry same tier
                    logger.error(f"JSON Contract Failed after retries ({call_id}).")
                    # Fallback to Stronger Tier?
                    if tier == LLMTier.T0:
                        logger.info("Escalating to T1 for JSON fix.")
                        executable = llms.t1.llm # raw llm or guided?
                        response_msg = await safe_llm_invoke(executable, input_msgs)
                        if response_msg.content and parse_json_safe(response_msg.content) is None:
                            if is_user_facing_call(call_id):
                                response_msg = AIMessage(content=build_final_response(response_msg.content, confidence=0.0))
                            else:
                                response_msg = AIMessage(
                                    content=json.dumps({
                                        "error": "json_contract_violation",
                                        "call_id": call_id,
                                        "raw": response_msg.content[:1000]
                                    })
                                )
            
            break # Success
            
        except Exception as e:
            logger.error(f"Run LLM Error: {e}")
            if attempt == max_retries: raise e

    # --- 5. POST-PROCESS ---
    if contract == "json":
        if response_msg.content:
            if parse_json_safe(response_msg.content) is None:
                if is_user_facing_call(call_id):
                    response_msg = AIMessage(content=build_final_response(response_msg.content, confidence=0.0))
                else:
                    response_msg = AIMessage(
                        content=json.dumps({
                            "error": "json_contract_violation",
                            "call_id": call_id,
                            "raw": response_msg.content[:1000]
                        })
                    )
        elif response_msg.tool_calls:
            response_msg = AIMessage(content="{}", tool_calls=response_msg.tool_calls)
        else:
            if is_user_facing_call(call_id):
                response_msg = AIMessage(content=build_final_response("", confidence=0.0))
            else:
                response_msg = AIMessage(content=json.dumps({"error": "empty_response", "call_id": call_id}))
    
    # Guardrails (No-Clarify)
    NO_CLARIFY_TARGETS = ["agent.system", "hooks.generate"]
    if call_id in NO_CLARIFY_TARGETS and response_msg.content:
        resolved = final_vars.get("resolved_choices", "")
        # ... logic as before ...
        has_preferences = "Using saved preference" in resolved or "Using saved standard setup" in resolved
        if has_preferences:
             content_to_check = response_msg.content
             parsed = parse_json_safe(response_msg.content)
             if isinstance(parsed, dict) and isinstance(parsed.get("text"), str):
                 content_to_check = parsed.get("text") or ""
             content_lower = content_to_check.lower()
             if "?" in content_to_check and ("clarify" in content_lower or "preference" in content_lower):
                  logger.warning("Clarification detected despite resolved choices. Regenerating...")
                  response_msg = AIMessage(content=build_final_response("I've used your standard preferences.", confidence=0.0))
                  meta["guardrail_triggered"] = True

    # Cache Store (T0)
    if cache_key and response_msg.content and not bypass_cache:
        # Simple size limit for cache preventing memory leak
        if len(_t0_cache) > 1000: _t0_cache.clear() 
        _t0_cache[cache_key] = response_msg.content

    guard.record_usage(unit)
    _log_call(call_id, prompt_text, response_msg.content, meta)
    
    # Log LLM Response
    duration_ms = (time.time() - start_time) * 1000
    response_text = response_msg.content if response_msg.content else ""
    # Estimate tokens (rough approximation)
    tokens_in = len(prompt_text) // 4
    tokens_out = len(response_text) // 4
    log_llm_done(call_id, response_text, tokens_in, tokens_out, duration_ms, model_name, cached=bool(cache_key and cache_key in _t0_cache))
    
    return response_msg, meta

def _mock_model_execution(prompt: str, call_id: str, variables: Dict[str, Any]) -> str:
    """Enhanced mock LLM response for testing and E2E."""
    if call_id == "controller":
        return json.dumps({
            "next_node": "research_gate",
            "execution_mode": "COLLECTING",
            "approval_required": False,
            "awaiting_user": False,
            "questions": [],
            "confidence": 0.9,
            "reason": "Mock decision: start research."
        })
    if call_id == "pipeline.research_gate":
        return json.dumps({"needs_research": True, "queries": ["zyvrix logo trends", "zyvrix tech brand"], "reason": "Researching Zyvrix tech."})
    if call_id == "pipeline.inspiration_gate":
        return json.dumps({"needs_inspiration": True, "queries": ["tech logo design inspiration"], "reason": "Looking for designs."})
    if call_id == "intent.clarify":
        return json.dumps({
            "intent": variables.get("current_intent", "CHAT_ONLY"),
            "confidence": 0.95,
            "user_act": "NEW_TASK",
            "needs_clarification": False
        })
    if call_id == "memory.extract":
        return json.dumps({
            "memories": [
                {"content": "brand_name: AI Agent", "type": "preference", "source": "user", "importance": 3, "justification": "Mock"}
            ]
        })
    if call_id == "memory.summarize":
        return json.dumps({"summary": "Mock summary of the conversation."})
    if call_id == "pipeline.synthesize":
        return json.dumps({
            "verified_notes": [
                {"note": "The topic is trending.", "sources": ["mock"], "confidence": "low"}
            ]
        })
    if call_id == "pipeline.qa":
        return json.dumps({"passed": True, "feedback": "Quality is good."})
    if call_id == "guard.scope":
        return json.dumps({"scope": "ALLOW", "reason": "Mock allow"})
    if call_id == "system.knowledge_router":
        return json.dumps({"relevant_categories": [], "reasoning": "Mock router"})
    if call_id == "conversation.respond":
        return json.dumps({
            "type": "answer",
            "text": "Mock response: hello! How can I help you?",
            "follow_ups": [],
            "actions": [],
            "sources": [],
            "confidence": 0.5
        })
    if call_id == "context_loop.verify_context":
        user_input = (variables.get("user_input") or "").lower()
        needs_research = any(k in user_input for k in ["latest", "news", "stat", "price", "update"])
        if needs_research:
            return json.dumps({
                "status": "RETRY",
                "missing_info": ["current facts"],
                "tool_calls": [{"tool": "search_web", "query": "latest " + (variables.get("user_input") or "")}],
                "reason": "Mock: needs research"
            })
        return json.dumps({"status": "READY", "reason": "Mock: enough info"})
    if call_id == "context_loop.finalize_context":
        user_input = variables.get("user_input", "")
        return json.dumps({"context_report": f"Context Report (mock): {user_input[:120]}"})
    if call_id == "planning_loop.classify":
        return json.dumps({"domain": "SOCIAL_CONTENT", "job_type": "post"})
    if call_id == "planning_loop.draft":
        return json.dumps({"steps": ["Draft content outline", "Generate copy", "Review for tone"], "notes": "Mock plan"})
    if call_id == "planning_loop.critic":
        return json.dumps({"status": "APPROVED"})
    if call_id == "planning_loop.finalize":
        return json.dumps({"final_prompt": "Final Instructions (mock): Generate the requested content with the given constraints."})
    if call_id == "tool.image_builder":
        return json.dumps({"prompt": "Mock image prompt --ar 1:1"})
    if call_id == "tools.deep_research":
        return json.dumps({"summary": "Mock deep research summary.", "sources": ["Internal Knowledge"]})
    if call_id == "naming.chat_title":
        return json.dumps({"title": "Mock Chat Title"})
    
    if "hook" in prompt.lower():
        return json.dumps({
            "type": "answer",
            "text": "1. Hook: Discover the future of AI!\n2. Hook: Why agentic coding is changing everything.",
            "follow_ups": [],
            "actions": [],
            "sources": [],
            "confidence": 0.4
        })
    
    return json.dumps({
        "type": "answer",
        "text": f"[MOCK] response for {call_id}: I am a helpful assistant.",
        "follow_ups": [],
        "actions": [],
        "sources": [],
        "confidence": 0.3
    })
