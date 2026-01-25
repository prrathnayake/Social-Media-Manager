"""
LLM Gateway
Centralized choke point for ALL LLM calls.
Enforces: ContextPolicy, quotas, audit logging, schema validation.

RULE: No direct llm.invoke() outside this module.
"""
from __future__ import annotations
import hashlib
import json
from typing import Any, Dict, Optional, List
from langchain_core.messages import SystemMessage, HumanMessage, BaseMessage
from app.prompt_compiler import builder
from app.context import ContextAssembler, get_user_id, get_project_dir
from app.usage import UsageGuard, UnitType
from app.logger import get_logger
from app.llms import LLMs

logger = get_logger()

# --- AUDIT LOG ---
GATEWAY_LOG_PATH = "data/llm_gateway.log"

def _log_call(call_id: str, policy_id: str, prompt_hash: str, 
              blocks: List[str], token_est: int, user_id: str, project_id: str):
    """Append audit entry for LLM call."""
    import os
    from datetime import datetime
    
    entry = {
        "timestamp": datetime.now().isoformat(),
        "call_id": call_id,
        "policy_id": policy_id,
        "prompt_hash": prompt_hash,
        "blocks": blocks,
        "token_estimate": token_est,
        "user_id": user_id,
        "project_id": project_id
    }
    
    os.makedirs(os.path.dirname(GATEWAY_LOG_PATH), exist_ok=True)
    with open(GATEWAY_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


class LLMGateway:
    """
    Centralized LLM invocation with policy enforcement.
    All LLM calls should go through this gateway.
    """
    
    def __init__(self, llms: LLMs, user_id: str = None, project_dir: str = None):
        self.llms = llms
        self.user_id = user_id or get_user_id()
        self.project_dir = project_dir or get_project_dir() or ""
        self.usage_guard = UsageGuard(self.project_dir, self.user_id)
    
    def invoke(self, call_id: str, variables: Dict[str, Any], 
               *, model_tier: str = None, state: Dict = None) -> Dict[str, Any]:
        """
        Invoke LLM through the gateway with full policy enforcement.
        
        Args:
            call_id: Registered PromptSpec call_id
            variables: Template variables
            model_tier: Override model tier (t0/t1/t2)
            state: Optional state for context assembly (only filtered fields used)
            
        Returns:
            Dict with 'response' (str) and 'meta' (audit info)
        """
        # 1. Build prompt via PromptBuilder
        result = builder.build(call_id=call_id, variables=variables)
        
        # 2. Get spec for policy
        spec = builder.registry.get(call_id)
        policy = getattr(spec, 'context_policy', None)
        policy_id = policy.__class__.__name__ if policy else "None"
        
        # 3. Apply ContextAssembler if policy exists and state provided
        final_prompt = result["final_prompt"]
        if policy and state:
            assembler = ContextAssembler(policy)
            context = assembler.assemble(state)
            # Inject filtered context if spec expects it
            if "{{context}}" in final_prompt:
                final_prompt = final_prompt.replace("{{context}}", json.dumps(context))
        
        # 4. Calculate audit metadata
        prompt_hash = hashlib.md5(final_prompt.encode()).hexdigest()[:12]
        token_est = len(final_prompt) // 4
        blocks = result.get("blocks_used", [])
        
        # 5. Quota check
        self.usage_guard.check_limit(UnitType.UTILITY_CALL)
        
        # 6. Select model
        model_role = getattr(spec, 'model_role', 'utility') if spec else 'utility'
        if model_tier:
            llm = getattr(self.llms, model_tier, self.llms.t0)
        elif model_role == "main":
            llm = self.llms.t2
        elif model_role == "research":
            llm = self.llms.t1
        else:
            llm = self.llms.t0
        
        # 7. Invoke LLM
        response = llm.invoke([SystemMessage(content=final_prompt)])
        
        # 8. Record usage
        self.usage_guard.record_usage(UnitType.UTILITY_CALL)
        
        # 9. Audit log
        _log_call(
            call_id=call_id,
            policy_id=policy_id,
            prompt_hash=prompt_hash,
            blocks=blocks,
            token_est=token_est,
            user_id=self.user_id,
            project_id=self.project_dir.split("/")[-1] if self.project_dir else ""
        )
        
        logger.info(f"LLM Gateway: {call_id} (policy={policy_id}, tokens~{token_est})")
        
        # 10. Parse response
        content = response.content if hasattr(response, 'content') else str(response)
        
        return {
            "response": content,
            "meta": {
                "call_id": call_id,
                "policy_id": policy_id,
                "prompt_hash": prompt_hash,
                "token_estimate": token_est
            }
        }
    
    def invoke_raw(self, call_id: str, prompt: str, 
                   *, model_tier: str = "t0") -> str:
        """
        Invoke with a pre-built prompt (use sparingly).
        Still logs and enforces quotas.
        """
        # Quota check
        self.usage_guard.check_limit(UnitType.UTILITY_CALL)
        
        # Calculate hash
        prompt_hash = hashlib.md5(prompt.encode()).hexdigest()[:12]
        token_est = len(prompt) // 4
        
        # Get model
        llm = getattr(self.llms, model_tier, self.llms.t0)
        
        # Invoke
        response = llm.invoke([SystemMessage(content=prompt)])
        
        # Record usage
        self.usage_guard.record_usage(UnitType.UTILITY_CALL)
        
        # Audit
        _log_call(
            call_id=call_id,
            policy_id="raw",
            prompt_hash=prompt_hash,
            blocks=[],
            token_est=token_est,
            user_id=self.user_id,
            project_id=self.project_dir.split("/")[-1] if self.project_dir else ""
        )
        
        logger.info(f"LLM Gateway (raw): {call_id} (tokens~{token_est})")
        
        return response.content if hasattr(response, 'content') else str(response)


# --- CONVENIENCE FUNCTION ---
_gateway_instance: Optional[LLMGateway] = None

def get_gateway(llms: LLMs = None) -> LLMGateway:
    """Get or create gateway instance."""
    global _gateway_instance
    if _gateway_instance is None and llms:
        _gateway_instance = LLMGateway(llms)
    return _gateway_instance

def invoke(call_id: str, variables: Dict[str, Any], llms: LLMs = None, **kwargs) -> Dict[str, Any]:
    """Convenience function for gateway invoke."""
    gateway = get_gateway(llms) or LLMGateway(llms)
    return gateway.invoke(call_id, variables, **kwargs)
