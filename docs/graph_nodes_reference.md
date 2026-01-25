# Agent Graph Node Reference

This document provides a technical deep-dive into the LangGraph nodes that power the agent's workflow. The graph determines the order of execution, state transitions, and tool usage.

## 🏗️ Graph Structure

The graph is built using `StateGraph` from the `langgraph` library. It follows a cyclic pattern controlled by a central `control_decision_node`, but shifts to a linear pipeline during the `EXECUTE` phase.

### Key Node Types
1.  **Routers**: Determine the next step (`scope_node`, `control_decision`).
2.  **Gates**: Decide *if* a sub-process is needed (`research_gate`, `inspiration_gate`).
3.  **Processors**: Perform heavy lifting (`synthesize`, `extract_patterns`, `generate`).
4.  **IO/Side Effects**: Interact with DB or Tools (`persist`, `rate_memory`, `run_tools`).

---

## 🚦 Node Reference

### 1. Entry & Scoping

| Node | Functionality | Key Logic |
|------|---------------|-----------|
| `scope_node` | Entry Point. Classifies intent and blocks off-topic queries. | • **Auto-Confirm**: If input matches regex confirmations (e.g., "Yes", "Execute"), it sets `intent_confirmed=True` immediately.<br>• **Classification**: Calls `ScopeGuardian` (T0 LLM) to label as `SOCIAL_MEDIA_RELATED`, `OUT_OF_SCOPE`, etc. |
| `guard_rail` | Refusal handler. | • Returns a polite error message if `scope_node` detects `OUT_OF_SCOPE`. |
| `gather_context` | Parallel context loading. | • **RAG**: Searches vector store (Top-4).<br>• **Organic**: Fetches relevant facts.<br>• **SQL**: Loads conversation history & summary.<br>• **Optimization**: Runs in 3 parallel threads. |

### 2. The Controller

| Node | Functionality | Key Logic |
|------|---------------|-----------|
| `control_decision` | The Central Brain. Decides `execution_mode` (Red/Yellow/Green). | • **Deterministic Overrides**: Regex checks for "Confirm"/"Stop" override the LLM to force state transitions.<br>• **Traffic Light**: Sets mode to `COLLECTING` (Research), `PROPOSE` (Plan), or `EXECUTE` (Action).<br>• **Packet Builder**: Sanitizes and truncates state before sending to LLM context. |

### 3. Collection Phase (Red Light)

| Node | Functionality | Key Logic |
|------|---------------|-----------|
| `research_gate` | Decides if web search is needed. | • **Latch**: Sets `research_done=True` to prevent loops.<br>• **LLM**: T0 model boolean check. |
| `research_collect`| Executes search. | • **Usage Guard**: Checks `UnitType.RESEARCH_RUN` quota.<br>• **Parallelism**: 5 concurrent searches via `ThreadPool`. |
| `synthesize` | Compresses search results. | • **T1 Model**: Turns raw HTML/Text into markdown bullet points (`verified_notes`). |
| `inspiration_gate`| Checks for design/style needs. | • **Latch**: Sets `inspiration_done=True`. |
| `inspiration_collect` | Searches for visual references. | • **Action**: Similar to research but focused on image queries. |
| `extract_patterns`| Analyzes design samples. | • **T1 Model**: Extracts "Hook Templates", "Carousel Flows", and "Design Cues". |

### 4. Execution Phase (Green Light)

**Note**: Once in this phase, the Router FORCES the linear path: `build_prompt` -> `generate` -> `run_tools`.

| Node | Functionality | Key Logic |
|------|---------------|-----------|
| `build_prompt` | Assembles the System Prompt. | • **Builder**: Uses `app/prompt_compiler.py` to merge specific blocks (Role, Context, Task).<br>• **Context Injection**: Injects RAG docs, verified notes, design patterns, and user brief.<br>• **Usage Guard**: Deducts `CHAT_TURN` cost. |
| `generate` | Calls the LLM to generate content/calls. | • **Dynamic Model**: Selects T1 (Std) or T2 (High) based on complexity.<br>• **Tool Binding**: Binds all available tools (`generate_image`, `schedule`, etc). |
| `run_tools` | Executes requested tools. | • **Security**: `safe_join` enforces path confinement.<br>• **Policy**: `ToolPolicy` checks user tier permissions.<br>• **Usage**: Deducts `ACTION` costs per call.<br>• **Loop**: Returns to `generate` if tools return output (ReAct pattern). |
| `qa_gate` | Quality Assurance (Optional). | • **Check**: Validates output against constraints.<br>• **Failure**: If failed, demotes mode to `PROPOSE` and asks user to confirm fixes. |

### 5. Persistence Phase

| Node | Functionality | Key Logic |
|------|---------------|-----------|
| `store_answer` | Standardizes output. | • Extracts the final AI string for storage. |
| `persist` | Saves to DB/JSONL. | • Appends `(User, AI)` pair to `messages` table and local `.jsonl` logs. |
| `rate_memory` | Learns from the interaction. | • **Hard Gate**: Only runs if `execution_mode == EXECUTE`.<br>• **Validator**: Rejects transient info methods.<br>• **Threading**: Runs asynchronously to not block response. |
| `summarize` | Compresses history. | • **Trigger**: Runs `utility_llm` if conversation > `summary_trigger_chars`. |

---

## 🔐 State Schema (`State` TypedDict)

The state object flows through all nodes. Key fields:

*   `execution_mode`: Controls the traffic light (`COLLECTING`, `PROPOSE`, `EXECUTE`).
*   `intent_confirmed`: Boolean flag. Once True, disables backtracking.
*   `skip_nodes`: List of nodes to bypass (optimization).
*   `organic_memories`: String blob of retrieved user facts.
*   `retrieved_docs`: String blob of RAG documents.
*   `scratch`: Dictionary for transient working data (cleared on reset).
*   `image_brief`: Structured object for image generation parameters.
