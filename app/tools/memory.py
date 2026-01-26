"""
Manual Memory Management Tools
Allows the agent to explicitly save or forget long-term facts/preferences.
"""
from langchain_core.tools import tool
from typing import Any
from app.logger import get_logger

logger = get_logger()

def make_memory_tools(organic_memory: Any):
    """
    Factory to create memory management tools bound to a specific OrganicMemory instance.
    """
    
    @tool
    def save_memory(content: str, importance: int = 3):
        """
        Save a significant fact or user preference to long-term memory.
        Use this when the user tells you something important about their brand, 
        audience, or style that you should remember across all future conversations.
        
        Args:
            content: The fact or preference to remember (e.g. "Brand name is Acme")
            importance: How critical this is (1-5, default 3)
        """
        try:
            # We assume 'agent' source for manual tool save
            organic_memory.add_memory(content, source="agent", mem_type="fact", importance=importance)
            return f"Successfully remembered: {content}"
        except Exception as e:
            logger.error(f"Failed to save memory: {e}")
            return f"Error saving memory: {e}"

    @tool
    def forget_memory(content: str):
        """
        Remove a fact or preference from long-term memory.
        Use this if the user says something is no longer true or if you saved a mistake.
        
        Args:
            content: The exact content of the memory to forget.
        """
        try:
            success = organic_memory.forget_memory(content)
            if success:
                return f"Successfully forgot: {content}"
            else:
                return f"Could not find a memory matching: {content}"
        except Exception as e:
            logger.error(f"Failed to forget memory: {e}")
            return f"Error forgetting memory: {e}"

    return [save_memory, forget_memory]
