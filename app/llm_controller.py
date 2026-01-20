from typing import Dict, Any, Tuple
from app.prompt_compiler import builder
from app.memory_resolver import resolver
from app.logger import get_logger
from app.usage import UsageGuard, UnitType, QuotaExceededError
from app.config import settings
import os

logger = get_logger()

async def run_llm(call_id: str, variables: Dict[str, Any], state: Dict[str, Any] = None) -> Tuple[str, Dict[str, Any]]:
    """
    Single Entry Point for all LLM calls.
    1. Resolves Memory deterministicly
    2. Compiles Prompt strict
    3. Executes Model (Mocked)
    4. Guardrails (No-Clarify)
    5. Returns text + metadata
    """
    if state is None:
        state = {}
        
    logger.info(f"run_llm called for {call_id}")
    
    # --- USAGE GUARD START ---
    # Map call_id to UnitType
    unit_map = {
        "agent.system": UnitType.CHAT_TURN,
        "hooks.generate": UnitType.COMPONENT_GEN,
        "pipeline.research_gate": UnitType.UTILITY_CALL,
        # ... others
    }
    unit = unit_map.get(call_id, UnitType.UTILITY_CALL)
    
    # Determine project dir (hacky: extract from state or use default?)
    # Ideally run_llm should be project-aware if usage is per-project DB
    # Using settings.data_dir/active_project from context if available
    project_name = variables.get("active_project", "default")
    project_dir = os.path.join(settings.data_dir, project_name)
    
    guard = UsageGuard(project_dir) 
    
    # 1. Check
    try:
        guard.check_limit(unit)
    except QuotaExceededError as e:
        logger.warning(f"Usage blocked: {e}")
        return f"🚫 Limit Reached: {e}", {"blocked": True}
    # --- USAGE GUARD END ---
    
    # 0. Get Spec from Registry
    spec = builder.registry.get(call_id)
    
    # 1. Resolve Memory
    # We pass the user query if it exists in variables, else empty
    query = variables.get("user_query", variables.get("user_input", ""))
    memory_vars = resolver.resolve(query, state, spec)
    
    # Merge variables: Explicit variables override memory variables (usually)
    # But for 'memory_user', we usually want the resolver's version unless explicitly overridden?
    # Let's say explicit vars > resolver > defaults
    final_vars = memory_vars.copy()
    final_vars.update(variables)
    
    # 2. Compile Prompt
    build_result = builder.build(call_id, final_vars)
    prompt_text = build_result["final_prompt"]
    meta = build_result["meta"]
    
    # Inject memory IDs into meta
    meta["memory_ids_used"] = memory_vars.get("_meta_memory_ids", [])
    
    # 3. Execute Model (Mock)
    # In real app: response = await model.generate(prompt_text)
    response_text = _mock_model_execution(prompt_text, spec.model_role)
    
    # 4. Guardrails (No-Clarify)
    # If resolved choices exist, we strictly forbid "What platform?" questions.
    if "No saved choices found" not in final_vars.get("resolved_choices", ""):
        if "?" in response_text or "clarify" in response_text.lower():
             logger.warning("Clarification detected despite resolved choices. Regenerating...")
             # Retry logic (Mocked: just force an answer)
             response_text = "[REGENERATED] Here is the content based on your standard setup..."
             meta["guardrail_triggered"] = True
    
             meta["guardrail_triggered"] = True
    
    # --- USAGE RECORD ---
    guard.record_usage(unit)
    # --------------------

    return response_text, meta

def _mock_model_execution(prompt: str, role: str) -> str:
    """Mock LLM response for testing."""
    if "hook" in prompt.lower():
        return "1. Hook one\n2. Hook two\n3. Hook three"
    if "research" in prompt.lower(): # pipeline.research_gate
        return '{"needs_research": false}'
    return "I am a helpful assistant."
