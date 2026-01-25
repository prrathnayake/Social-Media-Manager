from typing import Dict, Any, List, Optional
import os
import sqlite3
import json
from app.logger import get_logger
from memory.core import MemoryStore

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
        Returns a dictionary of variables to inject into the prompt.
        """
        policy = spec.memory_policy
        domains = spec.memory_domains
        
        logger.info(f"Resolving memory for {spec.call_id} (Policy: {policy}, Domains: {domains})")
        
        result = {
            "memory_user": "",
            "resolved_choices": "",
            "verified_facts": "",
            "_meta_memory_ids": []
        }
        
        if policy == "off":
            return result

        # --- Access Memory Stores ---
        project_dir = state.get("project_dir")
        if not project_dir:
            from app.config import settings
            project_dir = settings.data_dir
            
        db_path = os.path.join(project_dir, "project.sqlite3")
        store = None
        if os.path.exists(db_path):
            try:
                store = MemoryStore(db_path)
            except Exception as e:
                logger.warning(f"Failed to open MemoryStore: {e}")

        # ---------------------------------------------------------
        # 1. Resolved Choices (Deterministic Lookup)
        # ---------------------------------------------------------
        if store:
            resolved_text = self._fetch_resolved_choices(query, store)
            result["resolved_choices"] = resolved_text
        
        # ---------------------------------------------------------
        # 2. Strict / Minimal Logic
        # ---------------------------------------------------------
        if policy == "minimal":
            # Potentially add top 1 preference if critical
            pass
            
        elif policy == "strict":
            # Prefer using already retrieved memories from state if available
            stored_memories = state.get("organic_memories", "")
            
            # If state has no memories, but we have a store, fetch them (Non-semantic fallback)
            if not stored_memories and store:
                # Fetch distinct categories
                rules = self._fetch_items_by_type(store, "brand_rule", limit=5)
                prefs = self._fetch_items_by_type(store, "preference", limit=5)
                facts = self._fetch_items_by_type(store, "fact", limit=3)

                memory_block = []
                if rules:
                    memory_block.append("## STRICT RULES")
                    memory_block.extend([f"- {r}" for r in rules])
                if prefs:
                    memory_block.append("## USER PREFERENCES")
                    memory_block.extend([f"- {p}" for p in prefs])
                
                result["memory_user"] = "\n".join(memory_block)
                if facts:
                    result["verified_facts"] = "\n".join([f"- {f}" for f in facts])
            else:
                # Use what the graph already retrieved semantically
                result["memory_user"] = stored_memories

        return result

    def _fetch_resolved_choices(self, query: str, store: MemoryStore) -> str:
        """
        Check for 'setup' or 'standard_choice' records in the DB.
        """
        try:
            # Query the organic_memories table for setup-type items
            cur = store.conn.execute(
                "SELECT content FROM organic_memories WHERE type IN ('setup', 'standard_choice') AND is_active=1 LIMIT 1"
            )
            row = cur.fetchone()
            if row:
                return f"Using saved preference: {row[0]}"
        except Exception:
            pass
            
        return "No specific standard setup found for this project."

    def _fetch_items_by_type(self, store: MemoryStore, item_type: str, limit: int = 10) -> List[str]:
        """Fetch items from SQLite by type."""
        try:
            cur = store.conn.execute(
                "SELECT content FROM organic_memories WHERE type=? AND is_active=1 ORDER BY created_at DESC LIMIT ?",
                (item_type, limit)
            )
            return [row[0] for row in cur.fetchall()]
        except Exception as e:
            logger.warning(f"Failed to fetch {item_type} from DB: {e}")
            return []

# Singleton
resolver = MemoryResolver()
