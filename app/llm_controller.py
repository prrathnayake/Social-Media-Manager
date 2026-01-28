from typing import Dict, Any, Tuple, List
from app.prompt_compiler import builder
from app.memory_resolver import resolver
from app.logger import get_logger
from app.usage import UsageGuard, UnitType, QuotaExceededError
from app.config import settings
from app.llms import build_llms, select_model
from langchain_core.messages import SystemMessage, AIMessage, BaseMessage
import os
import json
import hashlib
from datetime import datetime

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

async def run_llm(
    call_id: str, 
    variables: Dict[str, Any], 
    state: Dict[str, Any] = None,
    messages: List[BaseMessage] = None,
    packet: Dict[str, Any] = None,
    tools: List[Any] = None,
    llms: Any = None
) -> Tuple[BaseMessage, Dict[str, Any]]:
    """
    Single Entry Point for all LLM calls.
    """
    if state is None:
        state = {}
        
    logger.info(f"run_llm called for {call_id}")
    
    # --- USAGE GUARD ---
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
        return f"🚫 Limit Reached: {e}", {"blocked": True}
    
    # 0. Get Spec from Registry
    spec = builder.registry.get(call_id)
    
    # 1. Resolve Memory
    query = variables.get("user_query", variables.get("user_input", ""))
    memory_vars = resolver.resolve(query, state, spec)
    
    final_vars = memory_vars.copy()
    final_vars.update(variables)
    
    # Auto-extract missing required variables from state if provided
    if state:
        for var in spec.required_vars:
            if var not in final_vars and var in state:
                final_vars[var] = state[var]
        
        # Add common convenience mappings
        if "creative_domain_lower" not in final_vars and "creative_domain" in state:
            final_vars["creative_domain_lower"] = state["creative_domain"].lower()
        if "prompt_state_lower" not in final_vars and "prompt_state" in state:
            final_vars["prompt_state_lower"] = state["prompt_state"].lower()
        if "recent_messages" not in final_vars and "messages" in state:
             final_vars["recent_messages"] = "\n".join([f"{m.type}: {m.content}" for m in state["messages"][-5:]])
    
    # 2. Compile Prompt
    print(f"DEBUG: run_llm call_id={call_id} final_vars={list(final_vars.keys())}")
    build_result = builder.build(call_id, final_vars)
    prompt_text = build_result["final_prompt"]
    meta = build_result.get("meta", {})
    
    meta["memory_ids_used"] = memory_vars.get("_meta_memory_ids", [])
    meta["call_id"] = call_id
    
    # 3. Execute Model
    if settings.llm_mock_mode:
        response_text = _mock_model_execution(prompt_text, call_id, final_vars)
        response_msg = AIMessage(content=response_text)
    else:
        if llms is None:
            llms = get_llms()
        if not packet:
            packet = {"user_message": query}
        llm = select_model(call_id, packet, llms)
        
        # --- GATEWAY TOOL FILTER (Layer 1) ---
        executable = llm.llm
        final_tools = []
        
        from app.specs import UNKNOWN_DOMAIN
        from app.tool_policy import SAFE_TOOLS, get_domain_allowed_tools, ToolPolicy
        
        creative_domain = state.get("creative_domain", UNKNOWN_DOMAIN)
        execution_mode = state.get("execution_mode", "COLLECTING")
        missing_fields = state.get("domain_missing_fields", [])
        
        # A. BLOCKLIST PREFIXES
        BLOCK_PREFIXES = ["controller.", "scope.", "intent.", "memory.", "policy.", "guard.", "control_decision"]
        is_util = any(call_id.startswith(p) for p in BLOCK_PREFIXES)
        
        # B/C/D Logic
        if tools and not is_util:
            if execution_mode != "EXECUTE" or creative_domain == UNKNOWN_DOMAIN or missing_fields:
                allowed_set = set(SAFE_TOOLS)
            else:
                allowed_set = set(SAFE_TOOLS)
                allowed_set.update(get_domain_allowed_tools(creative_domain))
            
            user_tier = state.get("user_tier", "pro")
            for t in tools:
                name = getattr(t, "name", None) or getattr(t, "__name__", str(t))
                if name in allowed_set and ToolPolicy.allow(name, user_tier):
                    final_tools.append(t)
            
            if final_tools:
                executable = executable.bind_tools(final_tools)

        # Structured Log Line
        log_data = {
            "call_id": call_id,
            "mode": execution_mode,
            "intent_confirmed": state.get("intent_confirmed", False),
            "domain": creative_domain,
            "job_type": state.get("job_type", "UNKNOWN"),
            "missing_fields": {"count": len(missing_fields), "list": missing_fields},
            "tools_requested": [getattr(t, "name", str(t)) for t in (tools or [])],
            "tools_bound": [getattr(t, "name", str(t)) for t in final_tools]
        }
        logger.info(f"LLM_GATEWAY_TRACE: {json.dumps(log_data)}")

        # Invoke real model with Resilience
        from app.utils.resilience import safe_llm_invoke
        
        input_msgs = messages if messages else [SystemMessage(content=prompt_text)]
        response_msg = await safe_llm_invoke(executable, input_msgs)
    
    # 4. Guardrails (No-Clarify)
    NO_CLARIFY_TARGETS = ["agent.system", "hooks.generate"]
    if call_id in NO_CLARIFY_TARGETS and response_msg.content:
        resolved = final_vars.get("resolved_choices", "")
        has_preferences = "Using saved preference" in resolved or "Using saved standard setup" in resolved
        if has_preferences:
            content_lower = response_msg.content.lower()
            is_questioning = "?" in response_msg.content
            is_stalling = "clarify" in content_lower or "preference" in content_lower or "choice" in content_lower
            if is_questioning and is_stalling:
                 logger.warning("Clarification detected despite resolved choices. Regenerating...")
                 response_msg = AIMessage(content="[REGENERATED] I've used your standard preferences to prepare this content.")
                 meta["guardrail_triggered"] = True
    
    guard.record_usage(unit)
    _log_call(call_id, prompt_text, response_msg.content, meta)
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
        return json.dumps({"in_scope": True, "reason": "Safe query."})
    
    if "hook" in prompt.lower():
        return "1. Hook: Discover the future of AI!\n2. Hook: Why agentic coding is changing everything."
    
    return f"[MOCK] response for {call_id}: I am a helpful assistant."
