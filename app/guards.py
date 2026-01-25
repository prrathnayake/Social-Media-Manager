"""
Production Guards - Watchdog, Approval Signals, Memory Filters.
"""
from __future__ import annotations
from typing import Set
from app.logger import get_logger
from app.security import audit_log

logger = get_logger()

# Max node executions per turn (prevent infinite loops)
MAX_NODE_EXECUTIONS_PER_TURN = 20

# --- APPROVAL SIGNAL DETECTION ---
APPROVAL_TOKENS: Set[str] = {
    "yes", "yep", "yeah", "sure", "ok", "okay", "go", "do it",
    "confirm", "proceed", "execute", "go ahead", "generate now",
    "approved", "lgtm", "looks good", "ship it", "create it",
    "use it", "use my prompt", "start generating", "generate image",
    "you decide", "you can decide", "decide for me", "your call"
}

PLATFORM_TOKENS: Set[str] = {
    "instagram", "tiktok", "linkedin", "twitter", "facebook", "youtube"
}

def is_approval(text: str) -> bool:
    """
    Centralized approval signal detection.
    Short confirmations or platform mentions = approval.
    """
    text_lower = text.lower().strip()
    
    # Very short and contains a known confirmation token
    if len(text_lower) < 40:
        if any(tok in text_lower for tok in APPROVAL_TOKENS):
            return True
        # Platform mention also treated as implicit approval for generation
        if any(tok in text_lower for tok in PLATFORM_TOKENS):
            return True
    
    return False


# --- DELEGATION DETECTION ---
DELEGATION_TOKENS: Set[str] = {
    "you decide", "you can decide", "decide for me", "your choice",
    "your call", "do what's best", "whatever works", "up to you",
    "surprise me", "dealer's choice", "you pick", "just go ahead"
}

def is_delegation(text: str) -> bool:
    """
    Detect when user delegates decision-making to the agent.
    """
    text_lower = text.lower().strip()
    return any(tok in text_lower for tok in DELEGATION_TOKENS)


# --- BRAND DESIGN DEFAULTS (Logo-Safe Assumptions) ---
BRAND_DEFAULTS = {
    "logo_type": "combination mark (symbol + wordmark)",
    "style": "modern minimal / geometric tech",
    "font": "modern sans-serif (Inter-like)",
    "colors": "black base + neon blue/cyan accents",
    "deliverables": ["SVG", "PNG", "1:1 avatar", "horizontal lockup"],
    "variations": 3,
    "industries_needing_research": ["medical", "legal", "finance", "crypto"]
}


# --- GRAPH WATCHDOG ---

class GraphWatchdog:
    """
    Tracks node executions per turn and triggers fallback on runaway loops.
    """
    def __init__(self, max_executions: int = MAX_NODE_EXECUTIONS_PER_TURN):
        self.max_executions = max_executions
        self.executions: dict[str, int] = {}  # node_name -> count
        self.total = 0
    
    def record(self, node_name: str) -> bool:
        """
        Record a node execution. Returns False if limit exceeded.
        """
        self.executions[node_name] = self.executions.get(node_name, 0) + 1
        self.total += 1
        
        if self.total > self.max_executions:
            logger.error(f"WATCHDOG: Max node executions ({self.max_executions}) exceeded!")
            audit_log.log_event("WATCHDOG_TRIGGERED", details={
                "total_executions": self.total,
                "node_counts": self.executions
            })
            return False
        
        return True
    
    def reset(self):
        """Reset for new turn."""
        self.executions = {}
        self.total = 0
    
    def get_counts(self) -> dict[str, int]:
        return self.executions.copy()


# --- MEMORY GUARDS ---

ASSUMPTION_PATTERNS = [
    "i assumed",
    "i'm assuming",
    "assuming that",
    "i guess",
    "guessing that",
    "probably means",
    "likely means"
]

def is_assumption(text: str) -> bool:
    """
    Check if text looks like an assumption that shouldn't be stored in memory.
    """
    text_lower = text.lower()
    return any(pattern in text_lower for pattern in ASSUMPTION_PATTERNS)

def validate_memory_candidate(content: str) -> tuple[bool, str]:
    """
    Validate whether a piece of text is safe to store as memory.
    Returns (is_valid, reason).
    """
    if not content or len(content.strip()) < 5:
        return False, "Content too short"
    
    if is_assumption(content):
        return False, "Contains assumption patterns"
    
    if len(content) > 2000:
        return False, "Content too long for memory"
    
    return True, "OK"
