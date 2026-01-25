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
    *   **Overrides**: The Router (`app/graph.py`) forces this path and ignores LLM attempts to "ask questions" during this phase.
    *   **Latching**: The `intent_confirmed` flag is latched to `True` to prevent backtracking until the action is complete.

## 2. Graph Nodes (`app/graph.py`)

*   **`scope_node`**: Entry point. Checks is this context safe?
*   **`greeting_router`**: Fast-path for "Hello".
*   **`control_decision`**: The Brain. Calls LLM to decide state transition (Red/Yellow/Green).
*   **`research_gate`**: Performs web search for context (Collecting phase).
*   **`inspiration_gate`**: Looks for design patterns/styles (Collecting phase).
*   **`build_prompt`**: Constructs the final prompt for the generation tool.
*   **`run_tools`**: Executes the actual Python tool (e.g., `generate_image`).
*   **`rate_memory`**: Post-execution extraction of facts.

## 3. Deterministic Overrides
User inputs like "Confirm" or "Stop" are handled by regex patterns in `ControlDecision` (`app/processors.py`). This bypasses the LLM's potential hesitation and forces the state machine into the correct mode immediately.
