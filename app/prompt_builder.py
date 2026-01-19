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
    pack: str = "default",
    summary: str = "",
    retrieved_docs: str = "",     # RAG content
    retrieved_memories: str = "", # Organic memory content
    pinned_memories: str = "",    # User-Managed Pinned Memories (Behavior Rules)
    verified_notes: str = "",     # Phase 3: Research
    design_patterns: str = "",    # Phase 3: Inspiration
    image_brief: Optional[dict] = None, # Current progress on image details
    prompt_state: str = "GATHERING", # Phase 4: Prompt State Machine
    recent_messages: List[Any],   # List of (role, content) tuples or Message objects
    user_input: str,
    tool_messages: Optional[List[BaseMessage]] = None,
    debug_dump: bool = False
) -> List[BaseMessage]:
    """
    Deterministically assemble the message list for the LLM following the 
    Agent Zero adaptation plan.
    """
    from app.prompts import get_modular_prompt, load_prompt
    from app.events import emit
    
    messages = []
    
    # --- STAGE 1: CORE IDENTITY ---
    emit("agent", "Building system core (role + communication)...")
    core_content = get_modular_prompt(["main.role", "main.communication"], pack)
    messages.append(SystemMessage(content=core_content))
    
    # --- STAGE 2: BEHAVIOR RULES ---
    if pinned_memories:
        emit("agent", "Injecting user-managed behavior rules...")
        messages.append(SystemMessage(content=f"# BEHAVIOR RULES (Must Follow)\n{pinned_memories}"))
    else:
        messages.append(SystemMessage(content="# BEHAVIOR RULES\n(No specific behavior overrides active)"))

    # --- STAGE 3: ENVIRONMENT & SOLVING ---
    emit("agent", "Setting environment constraints...")
    env_content = get_modular_prompt(["main.solving", "main.environment"], pack)
    messages.append(SystemMessage(content=env_content))

    # --- STAGE 4: TOOLS & CONTRACTS ---
    emit("agent", "Loading tool contracts...")
    # Base tool policy
    tool_policy = load_prompt("tools", pack)
    # Active tool contracts (we include all core ones for now, but could filter based on availability)
    tool_contracts = get_modular_prompt(["tools/nano_banana", "tools/social_post"], pack)
    
    tools_section = [tool_policy, tool_contracts]
    if image_brief:
        brief_str = "\n".join([f"- {k}: {v or 'MISSING'}" for k, v in image_brief.items()])
        tools_section.append(f"## CURRENT IMAGE BRIEF PROGRESS:\n{brief_str}")
        
        # --- PHASE 4: STATE MACHINE ENFORCEMENT ---
        if prompt_state == "GATHERING":
            tools_section.append("""
# STATE: GATHERING (STRICT)
You are currently GATHERING requirements.
CRITICAL: You are NOT colored authorized to call `generate_media_asset` yet.
ACTION: Ask 1-3 targeted clarifying questions to fill the 'MISSING' fields above.
""")
        elif prompt_state == "READY":
             tools_section.append("""
# STATE: READY
The brief is complete. You are authorized to call `generate_media_asset` now.
""")
        
    messages.append(SystemMessage(content="\n\n".join(tools_section)))

    # --- STAGE 5: RETRIEVED CONTEXT ---
    if retrieved_memories or retrieved_docs:
        emit("agent", "Integrating retrieved knowledge and memory...")
        
        ctx_parts = ["# RETRIEVED CONTEXT"]
        
        if retrieved_memories:
            content = _truncate(retrieved_memories, BUDGET_MEMORY)
            ctx_parts.append(f"## FACTUAL MEMORY:\n{content}")
            
        if retrieved_docs:
            content = _truncate(retrieved_docs, BUDGET_RAG)
            ctx_parts.append(f"## PROJECT KNOWLEDGE:\n{content}")
            
        messages.append(SystemMessage(content="\n\n".join(ctx_parts)))

    # --- STAGE 6: CONVERSATION HISTORY ---
    if summary or recent_messages:
        emit("agent", "Building conversation timeline...")
        
        if summary:
            content = _truncate(summary, BUDGET_SUMMARY)
            messages.append(SystemMessage(content=f"# CONVERSATION SUMMARY\n{content}"))

        # Add recent message history
        for item in recent_messages:
            if isinstance(item, tuple):
                role, content = item
                if role == "user":
                    messages.append(HumanMessage(content=content))
                else:
                    messages.append(AIMessage(content=content))
            elif isinstance(item, BaseMessage):
                messages.append(item)

    # --- STAGE 7: VERIFIED PIPELINE INPUTS (Phase 3) ---
    if verified_notes or design_patterns:
        emit("agent", "Injecting verified research & patterns...")
        parts = []
        if verified_notes:
            parts.append(f"# VERIFIED RESEARCH NOTES\nUse these facts as the source of truth:\n{verified_notes}")
        if design_patterns:
            parts.append(f"# DESIGN PATTERNS\nFollow these structures (do not copy verbatim, use as template):\n{design_patterns}")
            
        messages.append(SystemMessage(content="\n\n".join(parts)))

    # --- STAGE 8: CURRENT INPUT ---
    messages.append(HumanMessage(content=user_input))

    # --- STAGE 8: TOOL RESULTS (Iteration Pass) ---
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
