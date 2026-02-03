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
        return AIMessage(content=f"🚫 Limit Reached: {e}"), {"blocked": True}
    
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
                try:
                    # Clean markdown if present
                    text = response_msg.content.strip()
                    if text.startswith("```json"): text = text.split("```json")[1].split("```")[0]
                    elif text.startswith("```"): text = text.split("```")[1].split("```")[0]
                    # Parse test
                    json.loads(text.strip())
                except json.JSONDecodeError:
                    if attempt < max_retries:
                        logger.warning(f"JSON Contract Violation ({call_id}). Retrying...")
                        continue # Retry same tier
                    else:
                        logger.error(f"JSON Contract Failed after retries ({call_id}).")
                        # Fallback to Stronger Tier?
                        # If T0 failed, maybe try T1?
                        if tier == LLMTier.T0:
                            logger.info("Escalating to T1 for JSON fix.")
                            executable = llms.t1.llm # raw llm or guided?
                            # One last try with T1
                            response_msg = await safe_llm_invoke(executable, input_msgs)
            
            break # Success
            
        except Exception as e:
            logger.error(f"Run LLM Error: {e}")
            if attempt == max_retries: raise e

    # --- 5. POST-PROCESS ---
    
    # Guardrails (No-Clarify)
    NO_CLARIFY_TARGETS = ["agent.system", "hooks.generate"]
    if call_id in NO_CLARIFY_TARGETS and response_msg.content:
        resolved = final_vars.get("resolved_choices", "")
        # ... logic as before ...
        has_preferences = "Using saved preference" in resolved or "Using saved standard setup" in resolved
        if has_preferences:
             content_lower = response_msg.content.lower()
             if "?" in response_msg.content and ("clarify" in content_lower or "preference" in content_lower):
                  logger.warning("Clarification detected despite resolved choices. Regenerating...")
                  response_msg = AIMessage(content="[REGENERATED] I've used your standard preferences.")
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
                {"key": "brand_name", "value": "AI Agent", "confidence": 0.9, "source": "user"}
            ]
        })
    if call_id == "pipeline.synthesize":
        return "Synthesized research findings: The topic is trending."
    if call_id == "pipeline.qa":
        return json.dumps({"passed": True, "feedback": "Quality is good."})
    if call_id == "guard.scope":
        return json.dumps({"scope": "ALLOW", "reason": "Mock allow"})
    if call_id == "system.knowledge_router":
        return json.dumps({"relevant_categories": [], "reasoning": "Mock router"})
    if call_id == "conversation.respond":
        return "Mock response: hello! How can I help you?"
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
        return f"Context Report (mock): {user_input[:120]}"
    if call_id == "planning_loop.classify":
        return json.dumps({"domain": "SOCIAL_CONTENT", "job_type": "post"})
    if call_id == "planning_loop.draft":
        return json.dumps({"steps": ["Draft content outline", "Generate copy", "Review for tone"], "notes": "Mock plan"})
    if call_id == "planning_loop.critic":
        return json.dumps({"status": "APPROVED"})
    if call_id == "planning_loop.finalize":
        return "Final Instructions (mock): Generate the requested content with the given constraints."
    
    if "hook" in prompt.lower():
        return "1. Hook: Discover the future of AI!\n2. Hook: Why agentic coding is changing everything."
    
    return f"[MOCK] response for {call_id}: I am a helpful assistant."
