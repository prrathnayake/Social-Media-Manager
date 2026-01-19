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
from app.processors import (
    ResearchGate, InspirationGate, FactSynthesizer, 
    PatternExtractor, MemoryRater
)
from app.config import settings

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
    
    prompt_state: str # "GATHERING", "READY", "GENERATING"
    
    # --- Phase 3: Advanced Pipeline State ---
    needs_research: bool
    research_queries: List[str]
    research_facts: str
    verified_notes: str
    
    needs_inspiration: bool
    inspiration_queries: List[str]
    inspiration_samples: str
    design_patterns: str
    
    memories_to_store: List[dict] # For rate_memory_node
    # ----------------------------------------
    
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
    from app.agent_tools import (
        generate_social_content, generate_media_asset, 
        schedule_post, update_image_brief, search_web,
        ImageBrief # Import class for validation
    )
    tools = [calc, rag_tool, generate_social_content, generate_media_asset, schedule_post, update_image_brief, search_web]
    
    # Initialize Processors for Phase 3
    research_gate = ResearchGate(utility_llm)
    inspiration_gate = InspirationGate(utility_llm)
    fact_synthesizer = FactSynthesizer(utility_llm)
    pattern_extractor = PatternExtractor(utility_llm)
    memory_rater = MemoryRater(utility_llm)
    
    # Add save_memory tool if organic_memory is available
    if organic_memory:
        from langchain_core.tools import tool
        
        @tool(description="Save a specific fact or piece of information to the organic memory.")
        def save_memory(fact: str) -> str:
            """
            Save a specific fact or piece of information to the organic memory.
            """
            organic_memory.add_memory(fact)
            return f"Saved to memory: {fact}"
            
        @tool(description="Remove a specific fact or piece of information from the organic memory.")
        def forget_memory(fact: str) -> str:
            """
            Remove a specific fact or piece of information from the organic memory.
            """
            success = organic_memory.forget_memory(fact)
            return f"Forgot memory: {fact}" if success else f"Memory not found: {fact}"
            
        tools.append(save_memory)
        tools.append(forget_memory)
        
    logger.debug(f"Tools bound to LLM: {[t.name for t in tools]}")
    llm_with_tools = llm.bind_tools(tools)

    # --- NODE DEFINITIONS ---

    def retrieve_node(state: State) -> State:
        logger.debug(f"Retrieve node: searching RAG for '{state['user_input'][:50]}...'")
        emit("retrieve", "Loading project memory")
        
        # 0. Pinned User Memories
        try:
             pinned = store.get_user_pinned_memories()
             state["pinned_memories"] = "\n".join([f"- {m}" for m in pinned]) if pinned else ""
        except Exception as e:
            logger.error(f"Error loading pinned memories: {e}")
            state["pinned_memories"] = ""

        # 1. Project RAG Search
        emit("retrieve", "Searching knowledge base")
        try:
            docs = rag.search(state["user_input"], k=4)
            if docs:
                chunks = [f"[{i}] {d.page_content[:700]}" for i, d in enumerate(docs, 1)]
                state["retrieved_docs"] = "\n\n".join(chunks)
            else:
                state["retrieved_docs"] = ""
        except Exception as e:
            logger.error(f"Error in RAG retrieval: {e}", exc_info=True)
            state["retrieved_docs"] = "[RAG UNAVAILABLE]"

        # 2. Organic Memory Search
        emit("memory", "Loading long-term memory")
        state["organic_memories"] = ""
        if organic_memory:
            try:
                memories = organic_memory.search(state["user_input"], k=3)
                if memories:
                    state["organic_memories"] = "\n".join([f"- {m}" for m in memories])
            except Exception as e:
                logger.error(f"Error in Memory retrieval: {e}", exc_info=True)
            
        return state

    def load_memory_node(state: State) -> State:
        cid = state["conversation_id"]
        try:
            state["summary"] = store.get_summary(cid)
            state["recent"] = store.get_recent(cid, limit=recent_turns)
            p_data = prefs.load_preferences()
            state["preferences"] = json.dumps(p_data, indent=2) if p_data else ""
        except Exception as e:
            logger.error(f"Error loading memory: {e}", exc_info=True)
            state["summary"] = ""
            state["recent"] = []
        return state

    # --- PHASE 3 GATES & COLLECTORS ---

    def research_gate_node(state: State) -> State:
        emit("respond", "Checking if research is needed...")
        try:
            # We need standard context from state
            context = f"Project: {project_dir}\nSummary: {state.get('summary', '')}"
            result = research_gate.run(state["user_input"], context)
            
            state["needs_research"] = result.get("needs_research", False)
            state["research_queries"] = result.get("queries", [])
            logger.info(f"Research Gate: needed={state['needs_research']}, queries={state['research_queries']}")
        except Exception as e:
            logger.error(f"Research Gate failed: {e}")
            state["needs_research"] = False
        return state

    def research_collect_node(state: State) -> State:
        queries = state.get("research_queries", [])[:3] # Limit to 3
        if not queries:
            return state
            
        emit("tool", f"Researching: {queries[0]}...")
        raw_facts = []
        for q in queries:
            try:
                # Use search_web tool logic directly or invoke tool
                # Since we have the tool function available, we can invoke it via tool wrapper
                res = search_web.invoke({"query": q})
                raw_facts.append(f"Query: {q}\nResults:\n{res}")
            except Exception as e:
                logger.error(f"Search failed for {q}: {e}")
        
        state["research_facts"] = "\n\n".join(raw_facts)
        return state

    def synthesize_facts_node(state: State) -> State:
        facts = state.get("research_facts", "")
        if not facts:
            return state
        
        emit("respond", "Verifying and synthesizing facts...")
        try:
            result = fact_synthesizer.run(facts)
            notes = result.get("verified_notes", [])
            # Format as markdown bullets
            md_notes = "\n".join([f"- {n['note']} (Source: {', '.join(n.get('sources', []))})" for n in notes])
            state["verified_notes"] = md_notes
            logger.info(f"Synthesized {len(notes)} verified notes")
        except Exception as e:
            logger.error(f"Synthesize failed: {e}")
            state["verified_notes"] = ""
        return state

    def inspiration_gate_node(state: State) -> State:
        emit("respond", "Checking for design inspiration...")
        try:
            context = f"Summary: {state.get('summary', '')}"
            result = inspiration_gate.run(state["user_input"], context)
            
            state["needs_inspiration"] = result.get("needs_inspiration", False)
            state["inspiration_queries"] = result.get("queries", [])
            logger.info(f"Inspiration Gate: needed={state['needs_inspiration']}")
        except Exception as e:
            state["needs_inspiration"] = False
        return state

    def inspiration_collect_node(state: State) -> State:
        queries = state.get("inspiration_queries", [])[:3]
        if not queries: return state
        
        emit("tool", f"Finding inspiration: {queries[0]}...")
        samples = []
        for q in queries:
            try:
                res = search_web.invoke({"query": q})
                samples.append(f"Query: {q}\nResults:\n{res}")
            except Exception as e:
                pass
        state["inspiration_samples"] = "\n\n".join(samples)
        return state

    def extract_patterns_node(state: State) -> State:
        samples = state.get("inspiration_samples", "")
        if not samples: return state
        
        emit("respond", "Extracting design patterns...")
        try:
            result = pattern_extractor.run(samples)
            # Format nicely
            patterns = []
            if result.get("hook_templates"):
                patterns.append("## Hook Templates\n" + "\n".join(f"- {x}" for x in result["hook_templates"]))
            if result.get("carousel_blueprints"):
                patterns.append("## Carousel Flows\n" + "\n".join(f"- {x}" for x in result["carousel_blueprints"]))
            if result.get("design_cues"):
                patterns.append("## Design Cues\n" + "\n".join(f"- {x}" for x in result["design_cues"]))
            
            state["design_patterns"] = "\n\n".join(patterns)
        except Exception:
            state["design_patterns"] = ""
        return state
        
    # --- END PHASE 3 DEF ---

    from app.prompt_builder import build_messages

    def respond_node(state: State) -> State:
        logger.debug("Respond node: generating response")
        emit("respond", "Drafting final response")
        state.setdefault("answer", "")
        
        # --- Prompt State Logic ---
        brief_data = state.get("image_brief", {}) or {
            "subject": None, "action": None, "scene": None, "style": None,
            "aspect_ratio": "1:1", "lighting": "balanced", "camera": "standard",
            "must_keep": "", "must_avoid": ""
        }
        state["image_brief"] = brief_data # Ensure it's set
        
        # Calculate State
        brief_obj = ImageBrief(**brief_data)
        if brief_obj.is_complete():
            state["prompt_state"] = "READY"
        else:
            state["prompt_state"] = "GATHERING"
            
        logger.info(f"Prompt State: {state['prompt_state']}")
        
        try:
            # Build messages with injected Verified Nodes & Patterns
            msgs = build_messages(
                pack="default",
                summary=state.get("summary", ""),
                retrieved_docs=state.get("retrieved_docs", ""),
                retrieved_memories=state.get("organic_memories", ""),
                pinned_memories=state.get("pinned_memories", ""),
                image_brief=state.get("image_brief"),
                prompt_state=state.get("prompt_state", "GATHERING"),
                # Phase 3 Injections
                verified_notes=state.get("verified_notes", ""),
                design_patterns=state.get("design_patterns", ""),
                
                recent_messages=state.get("recent", []),
                user_input=state["user_input"],
                debug_dump=True
            )
            
            # Loop for tool calls
            for i in range(settings.max_tool_loops):
                resp = llm_with_tools.invoke(msgs)
                if not getattr(resp, "tool_calls", None):
                   state["answer"] = resp.content
                   break # Done
                   
                # Tools requested
                emit("tool", f"Executing {len(resp.tool_calls)} tool(s)")
                msgs.append(resp)
                
                for call in resp.tool_calls:
                    name = call["name"]
                    args = call.get("args", {})
                    call_id = call["id"]
                    
                    try:
                        if name == "calc": result = calc.invoke(args)
                        elif name == "search_project_docs": result = rag_tool.invoke(args)
                        elif name == "generate_social_content": result = generate_social_content.invoke(args)
                        elif name == "generate_media_asset": result = generate_media_asset.invoke(args)
                        elif name == "schedule_post": result = schedule_post.invoke(args)
                        elif name == "save_memory": result = save_memory.invoke(args)
                        elif name == "search_web": result = search_web.invoke(args)
                        elif name == "update_image_brief":
                            result = update_image_brief.invoke(args)
                        else: result = f"Error: unknown tool {name}"
                            
                        # Intercept brief updates
                        if isinstance(result, str) and result.startswith("BRIEF_UPDATE: "):
                             try:
                                 updates = json.loads(result.replace("BRIEF_UPDATE: ", ""))
                                 state["image_brief"].update(updates)
                                 result = "Brief updated successfully."
                             except: pass
                    except Exception as e:
                        result = f"Error executing {name}: {str(e)}"
                    msgs.append(ToolMessage(tool_call_id=call_id, content=str(result), name=name))
            else:
                final_resp = llm.invoke(msgs) # Force final
                state["answer"] = final_resp.content

        except Exception as e:
            logger.error(f"Error in respond node: {e}", exc_info=True)
            state["answer"] = f"I encountered an error: {str(e)}"
        
        return state

    def persist_node(state: State) -> State:
        emit("persist", "Saving conversation")
        try:
            cid = state["conversation_id"]
            store.add_message(cid, "user", state["user_input"])
            store.add_message(cid, "assistant", state["answer"])
            
            # JSONL Backup (simplified)
            chats_dir = os.path.join(project_dir, "chats")
            os.makedirs(chats_dir, exist_ok=True)
            with open(os.path.join(chats_dir, f"{cid}.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"role": "user", "content": state["user_input"], "ts": datetime.now().isoformat()}) + "\n")
                f.write(json.dumps({"role": "assistant", "content": state["answer"], "ts": datetime.now().isoformat()}) + "\n")
        except Exception as e:
            logger.error(f"Error persisting: {e}")
        return state
    
    def rate_memory_node(state: State) -> State:
        """Analyze recent conversation for important memories to save."""
        # Only rate if organic memory is enabled
        if not organic_memory: return state
        
        # Combine last turn
        conversation_snippet = f"User: {state['user_input']}\nAssistant: {state['answer']}"
        rag_context = state.get("retrieved_docs", "")
        
        try:
            memories = memory_rater.run(conversation_snippet, rag_context)
            if memories:
                emit("memory", f"Saving {len(memories)} new memories")
                for m in memories:
                    if m.get('importance', 0) >= 1: # Filter noise
                        organic_memory.add_memory(
                            content=m['content'],
                            source=m.get('source', 'agent'), # May be 'rag' now
                            mem_type=m.get('type', 'fact'),
                            importance=m.get('importance', 3),
                            expires_at=None # TODO: Calculate date from expires_in_days
                        )
        except Exception as e:
            logger.warning(f"Memory rating failed: {e}")
            
        return state

    def maybe_summarize_node(state: State) -> State:
        cid = state["conversation_id"]
        try:
            full = store.get_full_text(cid)
            if len(full) >= summary_trigger_chars:
                emit("memory", "Updating conversation summary")
                prompt = f"Summarize:\n{full}\nKeep goals, prefs, decisions."
                res = utility_llm.invoke([SystemMessage(content=prompt)])
                store.set_summary(cid, res.content)
        except: pass
        return state

    # --- GRAPH CONSTRUCTION ---
    g = StateGraph(State)
    g.add_node("retrieve", retrieve_node)
    g.add_node("load_memory", load_memory_node)
    g.add_node("research_gate", research_gate_node)
    g.add_node("research_collect", research_collect_node)
    g.add_node("synthesize", synthesize_facts_node)
    g.add_node("inspiration_gate", inspiration_gate_node)
    g.add_node("inspiration_collect", inspiration_collect_node)
    g.add_node("extract_patterns", extract_patterns_node)
    g.add_node("respond", respond_node)
    g.add_node("persist", persist_node)
    g.add_node("rate_memory", rate_memory_node)
    g.add_node("summarize", maybe_summarize_node)

    # Edges
    g.set_entry_point("retrieve")
    g.add_edge("retrieve", "load_memory")
    g.add_edge("load_memory", "research_gate")
    
    # Research Branch
    def check_research(state):
        return "research_collect" if state.get("needs_research") else "inspiration_gate"
    
    g.add_conditional_edges("research_gate", check_research)
    g.add_edge("research_collect", "synthesize")
    g.add_edge("synthesize", "inspiration_gate")
    
    # Inspiration Branch
    def check_inspiration(state):
        return "inspiration_collect" if state.get("needs_inspiration") else "respond"
        
    g.add_conditional_edges("inspiration_gate", check_inspiration)
    g.add_edge("inspiration_collect", "extract_patterns")
    g.add_edge("extract_patterns", "respond")
    
    # Core Tail
    g.add_edge("respond", "persist")
    g.add_edge("persist", "rate_memory")
    g.add_edge("rate_memory", "summarize")
    g.add_edge("summarize", END)

    return g.compile()
