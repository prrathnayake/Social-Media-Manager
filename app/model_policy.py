"""
Model Policy Module.
Defines Tiers, Routing Logic, and Cost/Risk controls for the LLM Gateway.
"""
from enum import Enum
from typing import Dict, Any, Optional
import re
from app.config import settings
from app.logger import get_logger

logger = get_logger()

class LLMTier(Enum):
    T0 = "t0" # Fast/Cheap (Routing, JSON control) -> gpt-4o-mini
    T1 = "t1" # Mid (Synthesis, Planning) -> gpt-4o
    T2 = "t2" # High (Reasoning, Creative) -> strong_model (gpt-4o/o1)

# --- ROUTING TABLE ---
# Maps regex patterns for call_id to LLMTier
ROUTING_TABLE = [
    (r"^controller.*", LLMTier.T0),
    (r"^guard.*", LLMTier.T0),
    (r"^memory.*", LLMTier.T0),
    (r"^router.*", LLMTier.T0),
    (r"^intent.*", LLMTier.T0),
    
    (r"^pipeline\.research.*", LLMTier.T0),
    (r"^pipeline\.qa.*", LLMTier.T0),
    (r"^pipeline\.synthesize.*", LLMTier.T1),
    
    (r"^agent\.system.*", LLMTier.T1),
    (r"^hooks\.generate.*", LLMTier.T1),
    (r"^generate.*", LLMTier.T1),
    (r"^run_tools.*", LLMTier.T1),
    
    (r"^strategy.*", LLMTier.T2),
    (r"^campaign.*", LLMTier.T2),
    (r"^creative.*", LLMTier.T2),
    (r"^publish.*", LLMTier.T2), # High risk = strong model guard
]

# --- OUTPUT CONTRACTS ---
# Schema enforcement requirements per namespace
CONTRACTS = {
    "controller": "json",
    "router": "json",
    "guard": "json", 
    "memory": "json",
    "pipeline.qa": "json"
}

class ModelPolicy:
    """
    Central logic for Model Selection, Budgeting, and Contracts.
    """
    
    @staticmethod
    def get_tier(call_id: str) -> LLMTier:
        """Resolve call_id to LLM Tier using Routing Table."""
        for pattern, tier in ROUTING_TABLE:
            if re.match(pattern, call_id):
                return tier
        return LLMTier.T1 # Default to Mid-Tier
        
    @staticmethod
    def should_cache(tier: LLMTier) -> bool:
        """Only cache T0 calls to save costs on repetitive ops."""
        return settings.enable_t0_cache and tier == LLMTier.T0

    @staticmethod
    def get_contract(call_id: str) -> Optional[str]:
        """Get output requirement (e.g. 'json') for a call_id."""
        # Simple string hit for now, can escalate to namespace regex if needed
        for prefix, contract in CONTRACTS.items():
            if call_id.startswith(prefix):
                return contract
        return "json"
        
    @staticmethod
    def check_strong_budget(current_calls: int, current_tokens: int) -> bool:
        """
        Check if we have budget for a T2 call.
        Returns match: True (Safe), False (Blocked/Degrade).
        """
        if current_calls >= settings.max_strong_calls_per_turn:
            return False
        if current_tokens >= settings.max_strong_tokens_per_turn:
            return False
        return True
