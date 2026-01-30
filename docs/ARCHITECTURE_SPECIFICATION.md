# 🧠 Social Media Agent (SMA) - Technical Deep Dive

This document provides an exhaustive technical description of the Social Media Agent (SMA), covering its architecture, core logic, and operational principles.

---

## 1. Core Vision & Design Philosophy

The SMA is not a simple "prompt wrapper." It is a **deterministic state machine** designed to solve the "Agentic Loop" problem (where AI gets stuck in cycles of research or clarification).

**Key Principles:**
- **Deterministic Routing**: AI decides labels, but code enforces the flow.
- **Context Firewall**: Restricted information flow based on task (`ContextPolicy`).
- **Standardized Intelligence Gateway**: A single, monitored choke point for all AI calls.
- **Asynchronous by Default**: Optimized for high-latency I/O (Web search, Image gen).

---

## 2. Orchestration Layer: LangGraph + Async

The project uses **LangGraph** to manage conversational state and logic branching.

### The "Deep Thinking" Pipeline
The agent operates in three distinct phases of cognition:

| Phase | Goal | Logic |
| :--- | :--- | :--- |
| **I. CONTEXT** | Gather Information | Loop `verify` -> `tool` until information is sufficient. Prevents "hallucinating constraints". |
| **II. PLANNING** | Design Approach | Iterative `draft` -> `critic` -> `refine` loop to ensure high-quality output. |
| **III. EXECUTE** | Perform Action | Linear execution of the finalized plan. |

### Autonomous Loops
Unlike simple chains, the SMA uses conditional loops:
1.  **Context Loop**: Automatically asks finding questions or searches the web if the user request is vague (e.g., "Post about this image" -> *Analyses image* -> *See's brand logo* -> *Searches brand voice*).
2.  **Planning Loop**: If the `PlanCritic` detects a safety violation or logical gap, it sends the planner back to the drawing board automatically.

### Latching Mechanism
Once a user confirms a plan, the `intent_confirmed` flag is set to `True`. The **Router** (`app/graph.py`) uses this to "lock" the agent into the execution pipeline, preventing the LLM from trying to ask more questions during the action phase.

---

## 3. The Intelligence Gateway (`run_llm`)

All AI interactions flow through `app/llm_controller.py:run_llm`. This is the most critical security and stability component in the project.

### Responsibilities:
1. **Model Selection**: Automatically selects between T0 (Fast/Mini), T1 (Standard), and T2 (High-Reasoning) based on the `call_id`.
2. **Quota Enforcement**: Checks the `UsageGuard` before every call to manage API costs.
3. **Audit Logging**: Saves every prompt, response, and token count to `data/llm_gateway.log`.
4. **The "No-Clarify" Guardrail**: If the agent has already resolved user preferences but tries to ask a question anyway, the gateway automatically regenerates a polite, action-oriented response.
5. **Tool Binding**: Dynamically attaches Python tools to the LLM when in `EXECUTE` mode.

---

## 4. Multi-Tier Memory Infrastructure

Memory is isolated per-project (`data/projects/<project_id>`) and follows a tiered structure:

### A. RAG (Augmented Knowledge) - `app/rag.py`
- **Source**: User-uploaded documents via `/ingest`.
- **Backend**: FAISS Vector Store + OpenAI Embeddings.
- **Logic**: Top-K relative chunks are injected into the prompt as `{{retrieved_docs}}`.

### B. Organic Memory - `memory/core.py`
- **Source**: Automated extraction from conversation.
- **Validation**: The `MemoryRater` (`app/processors.py`) uses a strict validator to reject transient or low-confidence information.
  - **Confidence Threshold**: Only classification results with `confidence >= 1.0` are accepted.
  - **Allowlist/Blocklist**: Phrases like "Option A" or vague statements are strictly blocked.
- **Storage**: Persistent SQLite DB.

### C. Global Knowledge System - `app/rag.py` (Global)
- **Source**: `knowledge/` folder containing sorted markdown subfolders (e.g., `ad_compliance`, `branding`).
- **Routing**: `KnowledgeRouter` (`app/processors.py`) scans user input to select only relevant subfolders based on a **Governance Manifest**.
- **Governance**: `knowledge/KNOWLEDGE_MANIFEST.md` defines rules, forbidden contexts, and priority levels used by the router.
- **Image Optimization**: If image generation is detected, the `nano_banana_prompting` folder is automatically routed.

### D. Context Assembler - `app/context.py`
- **Filtering**: Prevents "Context Bleed" by only injecting memory keys explicitly allowed by the `ContextPolicy` for a given prompt.

---

## 5. Security & Safety Firewalls

The agent features several layers of hardening to prevent leakage and misuse:

1. **Scope Guardian**: A pre-flight check that classifies if the user's query is within the domain of social media management. Off-topic queries (e.g., "Write a virus") are rejected at the edge.
2. **Path Confinement**: All file-based tools use `safe_join` (`app/security.py`) to prevent "Directory Traversal" attacks.
3. **Policy Guard**: Monitors I/O for sensitive patterns (regex/AI-based) and masks them before they are logged or returned to the user.

---

## 6. Logic Overrides & Determinism

To minimize LLM unpredictability, the system uses two "Hard Logic" patterns:

### A. Regex Overrides
In `app/processors.py` (`ControlDecision`), we don't just ask the LLM "What should I do?". We first run the user message against a set of regex patterns:
- If use says "Yes", "Confirm", or "Go ahead" -> Mode is forced to `EXECUTE`.

- If user says "Stop", "Cancel", or "No" -> Mode is forced to `COLLECTING` (Red).
- **Schema Enforcement**: The Controller output must include `"awaiting_user": boolean`. If `True`, the graph halts for user input. If `False`, it proceeds autonomously.
- **Result**: Immediate, 0-latency reaction to binary user signals.

### B. Node Latching
During the `EXECUTE` phase, the `Router` logic in `app/graph.py` ignores any LLM-requested node transitions and forces the linear path. This prevents the agent from "taking a detour" to search again when it should be fulfilling a confirmed prompt.

---

## 7. Data Isolation: Project Directories

The SMA supports multi-tenancy via a strictly partitioned file system:
- **Location**: `data/projects/<project_id>/`
- **Contents**:
  - `project.sqlite3`: Local organic memory.
  - `vector_store/`: FAISS index for local RAG.
  - `history.jsonl`: Local chat logs.
- **Switching**: The `/project <id>` slash command re-instantiates all connectors (DB, FAISS) to the new folder, ensuring zero data leakage between different brand contexts.

---

## 8. Prompt Engineering: Prompts-as-Code

Prompts are stored as modular `.md` files in `prompts/`.
- **`PromptSpec`**: Defines the "recipe" (which blocks to use, which variables are required).
  - **Required Variables**: The system prompt (`agent.system`) now requires comprehensive context including `organic_memories`, `pinned_memories`, `verified_notes`, `recent_messages`, `prompt_state_lower`, and `creative_domain_lower` to ensure the LLM has full situational awareness.
- **`PromptCompiler`**: Assembles these blocks at runtime, injecting default values if optional variables are missing.
- **Separation of Concerns**: Developers can update AI instructions without touching a single line of Python code.

---

## 7. Developer Onboarding Principles

- **No Placeholders**: Never use `print("doing search...")`. Use `emit("tool", ...)` for UI visibility.
- **Async Tooling**: All tools must be `async def` and support `ainvoke`.
- **Test-Driven Centralization**: Any direct call to `.invoke()` outside the gateway is a build-breaking violation, caught by `test_no_direct_llm_calls.py`.
