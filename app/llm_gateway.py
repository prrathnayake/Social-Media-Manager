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
from app.llm_controller import run_llm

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
    
    async def invoke(self, call_id: str, variables: Dict[str, Any], 
               *, model_tier: str = None, state: Dict = None) -> Dict[str, Any]:
        """
        Invoke LLM through the gateway with full policy enforcement.
        Now routes to run_llm for unified handling.
        """
        # We pass state and variables to run_llm
        # run_llm handles builder.build and ContextAssembler (via resolved memory and prompt specs)
        
        resp_msg, meta = await run_llm(
            call_id=call_id,
            variables=variables,
            state=state
        )
        
        return {
            "response": resp_msg.content,
            "meta": meta
        }
    
    async def invoke_raw(self, call_id: str, prompt: str, 
                   *, model_tier: str = "t0") -> str:
        """
        Invoke with a pre-built prompt.
        Routes to run_llm with manual message.
        """
        from langchain_core.messages import SystemMessage
        resp_msg, _ = await run_llm(
            call_id=call_id,
            variables={"prompt": prompt},
            messages=[SystemMessage(content=prompt)]
        )
        return resp_msg.content


# --- CONVENIENCE FUNCTION ---
_gateway_instance: Optional[LLMGateway] = None

def get_gateway(llms: LLMs = None) -> LLMGateway:
    """Get or create gateway instance."""
    global _gateway_instance
    if _gateway_instance is None and llms:
        _gateway_instance = LLMGateway(llms)
    return _gateway_instance

async def invoke(call_id: str, variables: Dict[str, Any], llms: LLMs = None, **kwargs) -> Dict[str, Any]:
    """Convenience function for gateway invoke."""
    gateway = get_gateway(llms) or LLMGateway(llms)
    return await gateway.invoke(call_id, variables, **kwargs)
