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
def load_prompt(name: str) -> str:
    """
    Load a prompt template by name.
    
    Args:
        name: Prompt name (e.g., "system", "summarize", "tools/social_post")
              The .md extension is added automatically.
    
    Returns:
        str: The prompt content.
    
    Raises:
        FileNotFoundError: If prompt file doesn't exist.
    """
    # Handle nested paths (e.g., "tools/social_post")
    path = os.path.join(PROMPTS_DIR, f"{name}.md")
    
    if not os.path.exists(path):
        logger.warning(f"Prompt file not found: {path}")
        raise FileNotFoundError(f"Prompt not found: {name}")
    
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    
    logger.debug(f"Loaded prompt: {name} ({len(content)} chars)")
    return content


def get_system_prompt() -> str:
    """Get the main system prompt, with fallback."""
    try:
        return load_prompt("system")
    except FileNotFoundError:
        logger.warning("System prompt not found, using default")
        return "You are a helpful CLI assistant."


def get_summarize_prompt() -> str:
    """Get the summarization prompt."""
    try:
        return load_prompt("summarize")
    except FileNotFoundError:
        return "Summarize the following conversation concisely."


def clear_prompt_cache():
    """Clear the cached prompts (useful if files change at runtime)."""
    load_prompt.cache_clear()
    logger.debug("Prompt cache cleared")
