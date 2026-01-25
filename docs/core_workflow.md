# Core Workflow & State Machine

The heart of the agent is a **LangGraph** workflow that enforces a strict "Traffic Light" state machine. This design prevents infinite loops ("Research Spirals") and ensures the agent commits to actions deterministically.

## 1. The "Traffic Light" State Machine

### 🔴 COLLECTING
*   **Status**: "I am listening."
*   **Purpose**: Understanding the user's intent.
*   **Behavior**:
    *   The agent asks clarifying questions or proposes research.
    *   It **CANNOT** run execution tools (image gen, social posting).
*   **Transitions**:
    *   To **PROPOSE** (Yellow) when sufficient info is gathered.
    *   Stays in **COLLECTING** if user asks for changes/stops.
    *   Allowed Nodes: `inspiration_gate`, `research_gate`.

### 🟡 PROPOSING
*   **Status**: "I have a plan."
*   **Purpose**: Getting user sign-off.
*   **Behavior**:
    *   The agent presents a structured plan.
    *   It waits for a "Confirm" or "Go ahead" signal.
*   **Transitions**:
    *   To **EXECUTE** (Green) if user confirms.
    *   Back to **COLLECTING** (Red) if user rejects/modifies.

### 🟢 EXECUTING (The "Pipeline")
*   **Status**: "I am doing it."
*   **Purpose**: Action.
*   **Behavior**:
    *   **Linear Pipeline**: Once entered, the graph flows: `build_prompt` -> `generate` -> `run_tools` -> `persist`.
    *   **Gateway**: All LLM interactions are routed through `app/llm_controller.py:run_llm`.
    *   **Async execution**: The entire pipeline is asynchronous, allowing non-blocking I/O.
    *   **Overrides**: The Router (`app/graph.py`) forces this path and ignores LLM attempts to "ask questions" during this phase.
    *   **Latching**: The `intent_confirmed` flag is latched to `True` to prevent backtracking until the action is complete.

## 2. Graph Nodes (`app/graph.py`)

All graph nodes are `async def` functions, orchestrated by LangGraph's `ainvoke`.

*   **`scope_node`**: Entry point. Calls `ScopeGuardian` via `run_llm` to classify intent.
*   **`greeting_router`**: Fast-path for "Hello".
*   **`control_decision`**: The Brain. Calls `run_llm` to decide state transition (Red/Yellow/Green).
*   **`research_gate`**: Performs web search for context (Collecting phase).
*   **`inspiration_gate`**: Looks for design patterns/styles (Collecting phase).
*   **`research_collect_node`**: Fetches research in parallel using `asyncio.gather` and `search_web.ainvoke`.
*   **`build_prompt`**: Constructs the final prompt for the generation tool.
*   **`generate`**: Final LLM call via the `run_llm` gateway, supporting dynamic tool binding.
*   **`run_tools`**: Executes tools asynchronously (e.g., `await selected_tool.ainvoke(args)`).
*   **`rate_memory`**: Post-execution extraction of facts via `run_llm`.

## 3. Deterministic Overrides
User inputs like "Confirm" or "Stop" are handled by regex patterns in `ControlDecision` (`app/processors.py`). This bypasses the LLM's potential hesitation and forces the state machine into the correct mode immediately.
