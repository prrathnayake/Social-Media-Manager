# Core Workflow & State Machine
 
The heart of the agent is a **Deep Thinking** workflow powered by **LangGraph**. Unlike simple chatbots, this agent "Thinks" (Gathers & Plans) before it "Speaks" (Executes), ensuring high-reliability outputs for complex tasks.
 
## 1. The Deep Thinking Model
 
### 🔴 Phase 1: Context Gathering (The "Research Loop")
*   **Goal**: Ensure the agent has sufficient information *before* starting.
*   **Logic**:
    *   **Verify**: The `ContextVerifier` node analyzes the user request against known data.
    *   **Loop**: If data is missing (e.g., "What is the client's hex code?"), it loops into `execute_tools_context`.
    *   **Exit**: Once verified, it generates a structure `Context Report`.
*   **Nodes**: `verify_context` -> `execute_tools_context` -> `generate_report`.
 
### 🟡 Phase 2: Planning (The "Reasoning Loop")
*   **Goal**: Create a robust plan of action, self-corrected before execution.
*   **Logic**:
    *   **Classify**: Determines the creative domain (e.g. `Branding`, `Social Media`, `Crisis Comms`).
    *   **Draft**: Creates V1 of the plan.
    *   **Critique**: The `PlanCritic` reviews V1 for safety, completeness, and alignment.
    *   **Refine**: If rejected, the plan is revised.
    *   **Finalize**: Produces the final instruction set.
*   **Nodes**: `classify_task` -> `draft_plan` -> `critic` -> `finalize_plan`.
 
### 🟢 Phase 3: Execution (The "Pipeline")
*   **Goal**: Execute the approved plan.
*   **Logic**:
    *   The LLM is now given the `Context Report` and `Final Plan`.
    *   It executes tools (Image Gen, Posting, etc.) linearly.
    *   Deviations are minimized because the "Thinking" is already done.
*   **Nodes**: `generate` -> `run_tools` -> `persist`.
 
 
## 2. Graph Nodes Reference
 
| Node Name | Function | Phase |
| :--- | :--- | :--- |
| **`scope_node`** | Classifies intent (Social Media vs. Off-topic). Entry point. | Entry |
| **`verify_context`** | Checks if gathered data meets requirements. | Context |
| **`execute_tools_context`** | Runs search/vision tools to gather missing data. | Context |
| **`generate_report`** | Synthesizes findings into a context object. | Context |
| **`classify_task`** | Determines the job type and domain. | Planning |
| **`draft_plan`** | Writes the initial execution steps. | Planning |
| **`critic`** | Adversarial review of the plan. | Planning |
| **`finalize_plan`** | Outputs the final prompt/instructions. | Planning |
| **`generate`** | Produces the final user-facing content/action. | Execution |
| **`run_tools`** | Executes side-effects (Save file, Post, etc.). | Execution |
 
## 3. Deterministic Overrides
 
While the "Thinking" is autonomous, the system still enforces safety:
*   **Scope Guard**: Off-topic queries are rejected immediately.
*   **Policy Guard**: Output is scanned for PII/Secrets before being shown.
*   **Max Loops**: The Context Loop has a hard limit (default: 3) to prevent infinite research spirals.
