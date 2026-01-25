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

### The "Traffic Light" State Machine
The agent operates in three distinct modes, visualized as a Traffic Light:

| Mode | Light | Goal | Logic |
| :--- | :--- | :--- | :--- |
| **COLLECTING** | 🔴 Red | Gather context. | Agent can search and ask questions, but **cannot** run tools. |
| **PROPOSE** | 🟡 Yellow | User Review. | Agent presents a plan and waits for a "Confirm"/ "Go ahead" signal. |
| **EXECUTE** | 🟢 Green | Production. | Once "latched," the graph follows a linear, non-branching pipeline. |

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
- **Storage**: Persistent SQLite DB.

### C. Context Assembler - `app/context.py`
- **Filtering**: Prevents "Context Bleed" by only injecting memory keys explicitly allowed by the `ContextPolicy` for a given prompt.

---

## 5. Security & Safety Firewalls

The agent features several layers of hardening to prevent leakage and misuse:

1. **Scope Guardian**: A pre-flight check that classifies if the user's query is within the domain of social media management. Off-topic queries (e.g., "Write a virus") are rejected at the edge.
2. **Path Confinement**: All file-based tools use `safe_join` (`app/security.py`) to prevent "Directory Traversal" attacks.
3. **Policy Guard**: Monitors I/O for sensitive patterns (regex/AI-based) and masks them before they are logged or returned to the user.

---

## 6. Prompt Engineering: Prompts-as-Code

Prompts are stored as modular `.md` files in `prompts/`.
- **`PromptSpec`**: Defines the "recipe" (which blocks to use, which variables are required).
- **`PromptCompiler`**: Assembles these blocks at runtime.
- **Separation of Concerns**: Developers can update AI instructions without touching a single line of Python code.

---

## 7. Developer Onboarding Principles

- **No Placeholders**: Never use `print("doing search...")`. Use `emit("tool", ...)` for UI visibility.
- **Async Tooling**: All tools must be `async def` and support `ainvoke`.
- **Test-Driven Centralization**: Any direct call to `.invoke()` outside the gateway is a build-breaking violation, caught by `test_no_direct_llm_calls.py`.
