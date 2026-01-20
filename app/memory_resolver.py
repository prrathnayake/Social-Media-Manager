from typing import Dict, Any, List
from app.logger import get_logger

logger = get_logger()

class MemoryResolver:
    """
    Resolves memory items (rules, preferences, facts) based on:
    - Call ID (via PromptSpec)
    - User Query
    - Memory Policy (OFF/MINIMAL/STRICT)
    - Domain Tags
    """
    
    def resolve(self, query: str, state: Dict[str, Any], spec: Any) -> Dict[str, Any]:
        """
        Returns a dictionary of variables to inject into the prompt,
        specifically populating 'memory_user', 'resolved_choices', 'verified_facts'.
        """
        policy = spec.memory_policy
        domains = spec.memory_domains
        
        logger.info(f"Resolving memory for {spec.call_id} (Policy: {policy}, Domains: {domains})")
        
        result = {
            "memory_user": "",
            "resolved_choices": "",
            "verified_facts": "",
            "_meta_memory_ids": [] # For logging
        }
        
        if policy == "off":
            return result

        # ---------------------------------------------------------
        # 1. Resolved Choices (Deterministic Pre-check)
        # ---------------------------------------------------------
        # Check if user query implies "use previous choices" OR if we are in a flow 
        # that demands them.
        # For this prototype, we mock the DB lookup.
        
        resolved_text = self._fetch_resolved_choices(query, domains)
        result["resolved_choices"] = resolved_text
        
        # ---------------------------------------------------------
        # 2. Strict / Minimal Logic
        # ---------------------------------------------------------
        if policy == "minimal":
            # Just resolved choices, maybe 1 top preference if critical
            pass
            
        elif policy == "strict":
            # a) Hard Rules (Must Follow)
            rules = self._fetch_items("rule", domains)
            
            # b) Preferences (relevant to query)
            prefs = self._fetch_items("preference", domains, limit=5)
            
            # c) Facts (Research)
            facts = self._fetch_items("fact", domains, limit=3)

            # Assemble 'memory_user' block
            memory_block = []
            if rules:
                memory_block.append("## STRICT RULES")
                memory_block.extend([f"- {r}" for r in rules])
                
            if prefs:
                memory_block.append("## USER PREFERENCES")
                memory_block.extend([f"- {p}" for p in prefs])
                
            result["memory_user"] = "\n".join(memory_block)
            
            # Assemble 'verified_facts' block
            if facts:
                 result["verified_facts"] = "\n".join([f"- {f}" for f in facts])
            
            # Record IDs (Mocking IDs for now)
            result["_meta_memory_ids"] = [f"mock_id_{i}" for i in range(len(rules) + len(prefs))]

        return result

    def _fetch_resolved_choices(self, query: str, domains: List[str]) -> str:
        """
        Deterministic logic to find standard setup.
        In real app, query DB for 'type=setup' or 'type=template'.
        """
        # Detection logic (simplistic for now)
        if "use my previous choices" in query.lower() or "standard setup" in query.lower():
            return "Using saved standard setup: TikTok, IG Reels, YouTube Shorts; Output: Trends Brief + 3 Concepts."
        
        # If we have a stored choice in state (not implemented yet), use it.
        return "No saved choices found."

    def _fetch_items(self, item_type: str, domains: List[str], limit: int = 10) -> List[str]:
        """
        Fetch items from vector store/DB filtering by type and domain.
        MOCK IMPLEMENTATION.
        """
        # Mock Database
        db = [
            {"type": "rule", "content": "No hashtags unless requested", "tags": ["style"]},
            {"type": "rule", "content": "Use 80s synthwave aesthetics", "tags": ["image_editing"]}, # Nano Banana
            {"type": "preference", "content": "Prefer short punchy sentences", "tags": ["style"]},
            {"type": "fact", "content": "Video gets 3x engagement", "tags": ["stats"]},
        ]
        
        filtered = []
        for item in db:
            if item["type"] == item_type:
                # Domain Overlap Check
                # If item has tags, and spec has domains, there must be overlap.
                # If spec domains is ["all"], include all.
                if "all" in domains:
                    filtered.append(item["content"])
                    continue
                
                # Check intersection
                if any(tag in domains for tag in item.get("tags", [])):
                    filtered.append(item["content"])
        
        return filtered[:limit]

# Singleton
resolver = MemoryResolver()
