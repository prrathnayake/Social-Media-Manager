"""
LangGraph orchestration module.
Defines the agent workflow: retrieve → load memory → respond → persist → summarize.
"""
from __future__ import annotations
from typing import TypedDict, List, Tuple, Any
import json
import os
from datetime import datetime
from datetime import datetime
from langgraph.graph import StateGraph, END

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage

from memory.core import MemoryStore
from app.rag import ProjectRAG
from app.llms import LLMs  # Import new module
from tools.core import calc, make_rag_search_tool
from app.logger import get_logger
from app.events import emit  # Agent Activity Stream

# Initialize logger
logger = get_logger()

# System prompt is now in config, removing local SYSTEM constant

class State(TypedDict):
    """
    TypedDict defining the state structure for the LangGraph workflow.
    """
    conversation_id: str
    user_input: str
    retrieved_docs: str
    organic_memories: str 
    pinned_memories: str
    summary: str
    preferences: str
    recent: List[Tuple[str, str]]
    image_brief: dict # Stores structured ImageBrief data as dict
    answer: str


def build_graph(
    llms: LLMs,  # Updated signature to accept model router
    store: MemoryStore, 
    rag: ProjectRAG, 
    prefs: Any, 
    recent_turns: int, 
    summary_trigger_chars: int, 
    project_dir: str,
    organic_memory: Any = None
):
    """
    Build and compile the LangGraph workflow.
    """
    logger.info("Building LangGraph workflow")
    logger.debug(f"Graph config: recent_turns={recent_turns}, summary_trigger_chars={summary_trigger_chars}")
    
    # Use models from router
    llm = llms.chat
    utility_llm = llms.utility
    
    # Create RAG search tool bound to this project's RAG
    rag_tool = make_rag_search_tool(rag)
    
    # Import agent tools locally
    from app.agent_tools import generate_social_content, generate_media_asset, schedule_post, update_image_brief
    tools = [calc, rag_tool, generate_social_content, generate_media_asset, schedule_post, update_image_brief]
    
    # Add save_memory tool if organic_memory is available
    if organic_memory:
        from langchain_core.tools import tool
        
        @tool
        def save_memory(fact: str) -> str:
            """
            Save a specific fact, preference, or learning to long-term memory.
            Use this when the user mentions something important that should be remembered forever.
            Example: "User prefers dark mode", "The API key is in .env", "Deployment script is deploy.sh"
            """
            organic_memory.add_memory(fact)
            return f"Saved to memory: {fact}"
            
        @tool
        def forget_memory(fact: str) -> str:
            """
            Forget/delete a specific fact from long-term organic memory.
            Use this when the user corrects a previous fact or asks to forget something.
            The 'fact' argument must be the exact text of the memory you want to delete (as seen in the prompt).
            Example: User says "I actually prefer light mode", you should call forget_memory("User prefers dark mode") and save_memory("User prefers light mode").
            """
            success = organic_memory.forget_memory(fact)
            if success:
                return f"Forgot memory: {fact}"
            return f"Memory not found: {fact}"
            
        tools.append(save_memory)
        tools.append(forget_memory)
        
    logger.debug(f"Tools bound to LLM: {[t.name for t in tools]}")
    
    # Bind tools to LLM for function calling
    llm_with_tools = llm.bind_tools(tools)
    logger.debug("LLM configured with tools")

    def retrieve_node(state: State) -> State:
        """
        LangGraph node: Retrieve relevant documents from RAG + Organic Memory.
        """
        logger.debug(f"Retrieve node: searching RAG for '{state['user_input'][:50]}...'")
        emit("retrieve", "Loading project memory")
        
        # 0. Pinned User Memories
        try:
             pinned = store.get_user_pinned_memories()
             state["pinned_memories"] = "\n".join([f"- {m}" for m in pinned]) if pinned else ""
             if pinned:
                 logger.debug(f"Loaded {len(pinned)} pinned user memories")
        except Exception as e:
            logger.error(f"Error loading pinned memories: {e}")
            state["pinned_memories"] = ""

        # 1. Project RAG Search
        emit("retrieve", "Searching knowledge base")
        try:
            docs = rag.search(state["user_input"], k=4)
            if docs:
                chunks = []
                for i, d in enumerate(docs, 1):
                    chunks.append(f"[{i}] {d.page_content[:700]}")
                state["retrieved_docs"] = "\n\n".join(chunks)
                logger.debug(f"Retrieved {len(docs)} relevant documents from Project RAG")
            else:
                state["retrieved_docs"] = ""
        except Exception as e:
            logger.error(f"Error in RAG retrieval: {e}", exc_info=True)
            state["retrieved_docs"] = "[RAG UNAVAILABLE] Project knowledge could not be loaded."

        # 2. Organic Memory Search
        emit("memory", "Loading long-term memory")
        state["organic_memories"] = ""
        if organic_memory:
            try:
                memories = organic_memory.search(state["user_input"], k=3)
                if memories:
                    state["organic_memories"] = "\n".join([f"- {m}" for m in memories])
                    logger.debug(f"Retrieved {len(memories)} organic memories")
            except Exception as e:
                logger.error(f"Error in Memory retrieval: {e}", exc_info=True)
            
        return state

    def load_memory_node(state: State) -> State:
        """
        LangGraph node: Load conversation memory from database.
        """
        cid = state["conversation_id"]
        logger.debug(f"Load memory node: loading memory for conversation {cid[:8]}...")
        
        try:
            state["summary"] = store.get_summary(cid)
            state["recent"] = store.get_recent(cid, limit=recent_turns)
            
            # Load preferences
            p_data = prefs.load_preferences()
            state["preferences"] = json.dumps(p_data, indent=2) if p_data else ""
            
            logger.debug(f"Loaded {len(state['recent'])} recent messages, summary={'exists' if state['summary'] else 'none'}")
        except Exception as e:
            logger.error(f"Error loading memory: {e}", exc_info=True)
            state["summary"] = ""
            state["recent"] = []
        
        return state

    from app.config import settings # Ensure settings is available
    from app.prompt_builder import build_messages

    def respond_node(state: State) -> State:
        """
        LangGraph node: Generate assistant response using updated Prompt Builder.
        """
        logger.debug("Respond node: generating response")
        emit("respond", "Planning response")
        state.setdefault("answer", "")
        state.setdefault("image_brief", {
            "subject": None, "action": None, "scene": None, "style": None,
            "aspect_ratio": "1:1", "lighting": "balanced", "camera": "standard",
            "must_keep": "", "must_avoid": ""
        })
        
        try:
            # Build initial message context using the new modular Prompt Pack system
            msgs = build_messages(
                pack="default", # Could be configurable in settings later
                summary=state.get("summary", ""),
                retrieved_docs=state.get("retrieved_docs", ""),
                retrieved_memories=state.get("organic_memories", ""),
                pinned_memories=state.get("pinned_memories", ""),
                image_brief=state.get("image_brief"),
                recent_messages=state.get("recent", []),
                user_input=state["user_input"],
                debug_dump=True
            )
            
            logger.debug(f"Built {len(msgs)} messages for LLM context")
            emit("respond", "Generating response")
            
            # Loop for tool calls (enforcing max_tool_loops)
            for i in range(settings.max_tool_loops):
                logger.debug(f"LLM pass {i+1}/{settings.max_tool_loops}")
                
                # Call LLM
                resp = llm_with_tools.invoke(msgs)
                
                # Check for tool calls
                if not getattr(resp, "tool_calls", None):
                   state["answer"] = resp.content
                   logger.debug(f"Response generated (no tools), length: {len(state['answer'])}")
                   emit("done", "Response ready")
                   return state
                   
                # Tools requested
                emit("tool", f"Executing {len(resp.tool_calls)} tool(s)")
                logger.info(f"LLM requested {len(resp.tool_calls)} tool call(s)")
                
                # Add the AI's request to the history
                msgs.append(resp)
                
                # Execute tools and append results
                for call in resp.tool_calls:
                    name = call["name"]
                    args = call.get("args", {})
                    call_id = call["id"]
                    logger.debug(f"Executing tool: {name} with args: {args}")
                    
                    try:
                        # Dispatch to tool
                        if name == "calc":
                            result = calc.invoke(args)
                        elif name == "search_project_docs":
                            result = rag_tool.invoke(args)
                        elif name == "generate_social_content":
                            result = generate_social_content.invoke(args)
                        elif name == "generate_media_asset":
                            result = generate_media_asset.invoke(args)
                        elif name == "schedule_post":
                            result = schedule_post.invoke(args)
                        elif name == "save_memory":
                            result = save_memory.invoke(args)
                        elif name == "update_image_brief":
                            result = update_image_brief.invoke(args)
                            # Actual update happens when we parse BRIEF_UPDATE below
                        else:
                            result = f"Error: unknown tool {name}"
                            
                        # Intercept brief updates to update state
                        if isinstance(result, str) and result.startswith("BRIEF_UPDATE: "):
                            try:
                                json_str = result.replace("BRIEF_UPDATE: ", "")
                                updates = json.loads(json_str)
                                state["image_brief"].update(updates)
                                logger.debug(f"Updated state['image_brief'] with {len(updates)} field(s)")
                                result = "Brief updated successfully."
                            except Exception as e:
                                logger.error(f"Failed to parse brief update: {e}")
                            
                    except Exception as e:
                        logger.error(f"Tool execution error for {name}: {e}", exc_info=True)
                        result = f"Error executing {name}: {str(e)}"
                    
                    # Append valid ToolMessage
                    msgs.append(ToolMessage(tool_call_id=call_id, content=str(result), name=name))
            
            # Force final response
            logger.warning("Max tool loops reached, forcing final response")
            final_resp = llm.invoke(msgs)
            state["answer"] = final_resp.content
            
        except Exception as e:
            logger.error(f"Error in respond node: {e}", exc_info=True)
            state["answer"] = f"I encountered an error: {str(e)}"
        
        return state

    def persist_node(state: State) -> State:
        """
        LangGraph node: Save conversation turn to database.
        
        This node persists both the user's input and the assistant's response to the
        database. This ensures the conversation history is saved for future reference
        and for building context in subsequent turns.
        
        The function adds two messages to the database:
        1. User message: role="user", content=state["user_input"]
        2. Assistant message: role="assistant", content=state["answer"]
        
        Both messages are associated with the same conversation_id, linking them
        together in the conversation thread. The database automatically adds timestamps.
        
        Errors are handled gracefully - if persistence fails, it's logged but doesn't
        stop the workflow. The user still sees the response, but it won't be saved.
        
        Args:
            state: The current workflow state containing:
                  - conversation_id: UUID identifying the conversation
                  - user_input: User's query (to be saved)
                  - answer: Assistant's response (to be saved)
                  - Other fields
        
        Returns:
            State: Unchanged state dictionary (this node doesn't modify state, only DB)
        
        Side Effects:
            - Inserts two rows into the 'messages' table
            - Commits database transaction
            - Logs persistence operation
            - Does NOT modify state
        
        Example:
            For conversation "abc-123":
            - Saves: ("abc-123", "user", "Hello")
            - Saves: ("abc-123", "assistant", "Hi! How can I help?")
        """
        emit("persist", "Saving conversation")
        try:
            cid = state["conversation_id"]
            logger.debug(f"Persist node: saving messages for conversation {cid[:8]}...")
            
            store.add_message(cid, "user", state["user_input"])
            store.add_message(cid, "assistant", state["answer"])
            
            # Agent Zero style: JSONL Backup
            chats_dir = os.path.join(project_dir, "chats")
            os.makedirs(chats_dir, exist_ok=True)
            log_path = os.path.join(chats_dir, f"{cid}.jsonl")
            
            with open(log_path, "a", encoding="utf-8") as f:
                # Log user turn
                entry_user = {
                    "timestamp": datetime.now().isoformat(),
                    "conversation_id": cid,
                    "role": "user", 
                    "content": state["user_input"]
                    # "project": project_dir (implicit in path)
                }
                f.write(json.dumps(entry_user) + "\n")
                
                # Log assistant turn
                entry_assistant = {
                    "timestamp": datetime.now().isoformat(),
                    "conversation_id": cid,
                    "role": "assistant", 
                    "content": state["answer"]
                }
                f.write(json.dumps(entry_assistant) + "\n")
                f.flush()
                
            logger.debug("Messages persisted successfully (DB + JSONL)")
        except Exception as e:
            logger.error(f"Error persisting messages: {e}", exc_info=True)
        
        return state

    def maybe_summarize_node(state: State) -> State:
        """
        LangGraph node: Conditionally generate conversation summary.
        
        This node checks if the conversation has grown long enough to warrant a summary.
        It compares the total character count of all messages against the threshold
        (summary_trigger_chars, default 12000). If below threshold, it does nothing.
        
        If above threshold, it:
        1. Retrieves the full conversation text from the database
        2. Sends it to the LLM with instructions to create a concise summary
        3. Saves the summary to the database (replacing any existing summary)
        
        The summary preserves important information like user preferences, project goals,
        decisions made, and open questions, while discarding less important details. This
        allows the system to maintain context without sending the entire conversation
        history in every request.
        
        The summary is "rolling" - it's regenerated each time the threshold is exceeded,
        incorporating all conversation history up to that point. This keeps it current
        and comprehensive.
        
        Args:
            state: The current workflow state containing:
                  - conversation_id: UUID for the conversation
                  - Other fields (not directly used)
        
        Returns:
            State: Unchanged state dictionary (this node only modifies database)
        
        Side Effects:
            - May query database for full conversation text
            - May make LLM API call to generate summary (costs tokens)
            - May update 'summaries' table in database
            - Logs summary generation if triggered
            - Does NOT modify state
        
        Example:
            If conversation has 15000 characters:
            - Retrieves full text
            - Generates summary: "- User building CLI tool\n- Prefers Python\n- Need RAG docs"
            - Saves summary, which will be used in future turns
        """
        cid = state["conversation_id"]
        logger.debug(f"Summarize node: checking if summary needed for {cid[:8]}...")
        
        try:
            full = store.get_full_text(cid)
            full_len = len(full)
            logger.debug(f"Full conversation length: {full_len} chars (threshold: {summary_trigger_chars})")
            
            if full_len < summary_trigger_chars:
                logger.debug("Conversation below threshold, skipping summary")
                return state
            
            logger.info(f"Generating summary (conversation length: {full_len} chars)")
            
            prompt = f"""Summarize this conversation for future context.

Keep:
- stable user preferences
- project/task goals
- decisions made
- open tasks/questions

Be short, bullet points, no fluff.

Conversation:
{full}
"""

            summary_resp = utility_llm.invoke([SystemMessage(content=prompt)])
            store.set_summary(cid, summary_resp.content)
            logger.info(f"Summary generated and saved using Utility LLM ({len(summary_resp.content)} chars)")
            
        except Exception as e:
            logger.error(f"Error generating summary: {e}", exc_info=True)
        
        return state

    # Build the graph
    logger.debug("Creating StateGraph")
    g = StateGraph(State)
    
    # Add nodes
    g.add_node("retrieve", retrieve_node)
    g.add_node("load_memory", load_memory_node)
    g.add_node("respond", respond_node)
    g.add_node("persist", persist_node)
    g.add_node("summarize", maybe_summarize_node)
    logger.debug("All nodes added to graph")
    
    # Define workflow edges
    g.set_entry_point("retrieve")
    g.add_edge("retrieve", "load_memory")
    g.add_edge("load_memory", "respond")
    g.add_edge("respond", "persist")
    g.add_edge("persist", "summarize")
    g.add_edge("summarize", END)
    logger.debug("Graph edges defined")
    
    # Compile and return
    compiled = g.compile()
    logger.info("LangGraph workflow compiled successfully")
    return compiled

