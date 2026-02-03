from __future__ import annotations
from dataclasses import dataclass, field
from typing import Set, List, Dict, Any, Optional
import contextvars
from app.logger import get_logger

logger = get_logger()

# Context Variables (Restoring lost functionality)
_user_id_ctx = contextvars.ContextVar("user_id", default="local")
_project_dir_ctx = contextvars.ContextVar("project_dir", default=None)
_conversation_id_ctx = contextvars.ContextVar("conversation_id", default=None)

def set_user_id(uid: str):
    _user_id_ctx.set(uid)

def get_user_id() -> str:
    return _user_id_ctx.get()

def set_project_dir(path: str):
    _project_dir_ctx.set(path)

def get_project_dir() -> Optional[str]:
    return _project_dir_ctx.get()

def set_conversation_id(conversation_id: Optional[str]):
    _conversation_id_ctx.set(conversation_id)

def get_conversation_id() -> Optional[str]:
    return _conversation_id_ctx.get()

@dataclass
class ContextPolicy:
    """
    Defines strict rules for what is allowed in a prompt's context.
    """
    # Block Filtering
    allowed_blocks: Set[str] = field(default_factory=set) # If empty, all blocks in Spec are allowed? Or strict whitelist? 
                                                          # Let's say if NOT empty, strict whitelist. 

    # Memory Filtering
    allowed_memory_keys: Set[str] = field(default_factory=set)
    include_chat_summary: bool = False
    include_recent_turns: int = 0
    
    # Asset Filtering
    include_assets: bool = False
    allowed_asset_types: Set[str] = field(default_factory=set)
    only_approved_assets: bool = True

    # RAG / Docs
    include_rag: bool = False
    
    @staticmethod
    def minimal() -> ContextPolicy:
        """Safe default: No memory, no assets, just input."""
        return ContextPolicy()

    @staticmethod
    def standard_chat() -> ContextPolicy:
        """Standard chat: Recent history + summaries, no deep assets."""
        return ContextPolicy(
            include_chat_summary=True,
            include_recent_turns=5
        )

class ContextAssembler:
    """
    Worker that builds the variables dict based on Policy.
    """
    @staticmethod
    def build(state: Dict[str, Any], policy: Optional[ContextPolicy]) -> Dict[str, Any]:
        """
        Assemble the context variables.
        """
        if not policy:
            policy = ContextPolicy.minimal()
            
        ctx = {}
        
        # 1. Chat History
        if policy.include_recent_turns > 0:
            # Assume state has "messages" list
            msgs = state.get("messages", [])
            # Simple truncation for now - in reality might need string formatting
            ctx["recent_messages"] = msgs[-policy.include_recent_turns:]
        else:
            ctx["recent_messages"] = []
            
        if policy.include_chat_summary:
            ctx["summary"] = state.get("summary", "")
        else:
            ctx["summary"] = ""
            
        # 2. Memory (Placeholder for now - assumes state has 'memories' dict or similar)
        # In real impl, this might query the MemoryStore based on keys.
        # For now, we look at what's in 'state' or 'packet' passed as state.
        
        # 3. Assets
        if policy.include_assets:
            # This would interface with AssetManager.
            # For now, placeholder.
            pass
            
        return ctx
