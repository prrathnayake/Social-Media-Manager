"""
Centralized Prompt Loader Module.
Loads prompt templates from the prompts/ folder.
"""
from __future__ import annotations
import os
from functools import lru_cache
from app.logger import get_logger

logger = get_logger()

# Base directory for prompts
PROMPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prompts")



@lru_cache(maxsize=32)
def load_prompt(name: str, pack: str = "default") -> str:
    """
    Load a prompt template by name from a specific pack.
    Fallback to 'default' pack if not found in custom pack.
    
    Args:
        name: Prompt name (e.g., "main.role", "tool.nano_banana")
        pack: Pack name subdirectory (defaults to "default")
    
    Returns:
        str: The prompt content.
    """
    # 1. Try custom pack
    if pack != "default":
        path = os.path.join(PROMPTS_DIR, pack, f"{name}.md")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()

    # 2. Fallback to default pack
    path = os.path.join(PROMPTS_DIR, "default", f"{name}.md")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    logger.warning(f"Prompt file not found: {name} (pack: {pack})")
    raise FileNotFoundError(f"Prompt not found: {name}")


def get_modular_prompt(parts: list[str], pack: str = "default") -> str:
    """Load and join multiple prompt parts."""
    content = []
    for p in parts:
        try:
            content.append(load_prompt(p, pack))
        except FileNotFoundError:
            continue
    return "\n\n".join(content)


def get_summarize_prompt() -> str:
    """Get the summarization prompt."""
    try:
        return load_prompt("summarize")
    except FileNotFoundError:
        return "Summarize the following conversation concisely."


def clear_prompt_cache():
    """Clear the cached prompts."""
    load_prompt.cache_clear()
    logger.debug("Prompt cache cleared")
