from __future__ import annotations
import os
import json
from typing import List, Optional, Any
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage, BaseMessage
from app.logger import get_logger

logger = get_logger()

# Character budgets for context sections
BUDGET_MEMORY = 1500
BUDGET_RAG = 2500
BUDGET_SUMMARY = 1000

def _truncate(text: str, budget: int) -> str:
    """Truncate text to budget, ensuring we don't cut in middle of lines if possible."""
    if len(text) <= budget:
        return text
    return text[:budget] + "\n...(truncated)..."

def build_messages(
    *,
    system_prompt: str,
    project_prompt: str = "",
    summary: str = "",
    retrieved_docs: str = "",     # RAG content
    retrieved_memories: str = "", # Organic memory content
    pinned_memories: str = "",    # User-Managed Pinned Memories
    recent_messages: List[Any],   # List of (role, content) tuples or Message objects
    user_input: str,
    tool_messages: Optional[List[BaseMessage]] = None,
    debug_dump: bool = False
) -> List[BaseMessage]:
    """
    Deterministically assemble the message list for the LLM.
    """
    messages = []
    
    # 1. System Rules
    if system_prompt:
        messages.append(SystemMessage(content=system_prompt))
        
    # 2. Project Rules
    if project_prompt:
        messages.append(SystemMessage(content=f"PROJECT CONTEXT:\n{project_prompt}"))

    # 3. User-Managed (Pinned) Memory - High Priority
    if pinned_memories:
        messages.append(SystemMessage(content=f"USER-MANAGED MEMORY (Must Follow):\n{pinned_memories}"))

    # 4. Long-Term Memory (Organic)
    if retrieved_memories:
        content = _truncate(retrieved_memories, BUDGET_MEMORY)
        messages.append(SystemMessage(content=f"LONG-TERM MEMORY (Facts/Learnings):\n{content}"))

    # 4. Project Knowledge (RAG)
    if retrieved_docs:
        content = _truncate(retrieved_docs, BUDGET_RAG)
        messages.append(SystemMessage(content=f"PROJECT KNOWLEDGE (RAG):\n{content}"))

    # 5. Conversation Summary
    if summary:
        content = _truncate(summary, BUDGET_SUMMARY)
        messages.append(SystemMessage(content=f"CONVERSATION SUMMARY:\n{content}"))

    # 6. Recent Messages
    # recent_messages might be tuples (role, content) or Message objects
    for item in recent_messages:
        if isinstance(item, tuple):
            role, content = item
            if role == "user":
                messages.append(HumanMessage(content=content))
            else:
                messages.append(AIMessage(content=content))
        elif isinstance(item, BaseMessage):
            messages.append(item)

    # 7. User Input
    # Note: If we are in a tool loop (tool_messages exists), the user_input is usually 
    # already part of the history or we might need to be careful not to duplicate.
    # Typically in LangGraph 'respond' node, user_input is the *current* turn.
    # But if we have tool outputs, it means we already sent user_input once.
    # The logic in graph.py typically appends current input to the end.
    # Let's assume user_input is ALWAYS the latest human message to be added.
    messages.append(HumanMessage(content=user_input))

    # 8. Tool Messages (If we are in the second pass of a loop)
    # These effectively come AFTER the user input in the chat history for the model to see result.
    if tool_messages:
        messages.extend(tool_messages)

    # Debug Dump
    if debug_dump or os.getenv("SMA_DEBUG_PROMPT") == "1":
        _dump_prompt(messages)

    return messages

def _dump_prompt(messages: List[BaseMessage]):
    """Dump the assembled prompt to a file for debugging."""
    try:
        from app.config import settings
        debug_dir = os.path.join(settings.data_dir, "debug")
        os.makedirs(debug_dir, exist_ok=True)
        
        dump_path = os.path.join(debug_dir, "last_prompt.json")
        data = []
        for m in messages:
            data.append({
                "type": m.type,
                "content": m.content,
                "token_est": len(m.content) // 4
            })
            
        with open(dump_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        # logger.debug(f"Dumped prompt to {dump_path}")
    except Exception as e:
        logger.warning(f"Failed to dump debug prompt: {e}")
