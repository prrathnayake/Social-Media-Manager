# Social Media Agent (SMA) - Project Report

A production-grade, autonomous AI agent built with **LangGraph**. It features a deterministic state machine, strict memory gating, and enterprise-grade security hardening.

> [!IMPORTANT]
> **Learning the Logic:**
> - 📄 **[Technical Deep Dive](docs/ARCHITECTURE_SPECIFICATION.md)**: Exhaustive technical specification of all components.
> - 📊 **[Visual Flow Diagrams](docs/FLOW_DIAGRAMS.md)**: Diagrams for the State Machine, Gateway, and Memory Loop.

---

## 🏗️ Architecture

The agent operates on a **LangGraph** orchestration layer, defining a strict state machine that governs behavior.

## 🏗️ Architecture

The agent operates on a **Deep Thinking** architecture (Context -> Plan -> Execute), designed for autonomous problem solving rather than simple chat-response.

### 1. The Deep Thinking Loop
To handle complex tasks effectively, the workflow follows a multi-phase cognitive process:

1.  🔴 **Context Loop (GATHERING)**:
    *   **Goal**: Autonomously gather all necessary information before attempting a task.
    *   **Nodes**: `verify_context` -> `execute_tools_context` -> `verify_context`.
    *   **Behavior**: The agent loops efficiently, executing tools (Search, Vision) until the `ContextVerifier` is satisfied. It produces a **Context Report**.

2.  🟡 **Planning Loop (PLANNING)**:
    *   **Goal**: rigorous planning and self-correction.
    *   **Nodes**: `classify_task` -> `draft_plan` -> `critic` -> `finalize_plan`.
    *   **Behavior**:
        *   **Classify**: Identifies the domain (Content, Branding, Strategy).
        *   **Draft**: Creates an initial step-by-step plan.
        *   **Critic**: An internal adversarial step to find flaws or missing angles.
        *   **Finalize**: Produces the master blueprint for execution.

3.  🟢 **Execution Phase (EXECUTE)**:
    *   **Goal**: Perform the work with high precision using the plan.
    *   **Nodes**: `generate` -> `run_tools` -> `persist`.
    *   **Behavior**: The agent executes the finalized plan using the gathered context, ensuring output matches the verified requirements.

### 2. Core Components

| **Gateway** | Centralized async choke point for ALL LLM calls, logging, and quotas. | `app/llm_controller.py` |
| **Controller** | The brain (`ControlDecision`) that decides the next step based on state. | `app/processors.py` |
| **Router** | Deterministic logic that enforces state boundaries in the async graph. | `app/graph.py` |
| **Prompt Compiler** | Dynamic prompt assembly from markdown templates. | `app/prompt_compiler.py` |
| **Memory Store** | SQLite-based storage for organic memories and summaries. | `memory/core.py` |
| **Usage Guard** | Rate limiting and cost control system. | `app/usage.py` |

---

## 🧠 Memory System

The agent uses a sophisticated tiered memory architecture:

*   **Short-Term**: Current conversation window (managed by LangChain).
*   **Vector (RAG)**: Semantic search for uploaded documents (`/ingest`).
*   **Organic Memory**:
    *   **Extraction**: The agent passively extracts "facts" and "preferences" from user messages.
    *   **Hard Gating**: A strict `MemoryRater` validator ensures only high-confidence, non-transient info is saved. It rejects phrases like "I might want" or "Option A" to prevent pollution.
    *   **Sanitization**: Memories are vetted against blocklists.

---

## 🛡️ Security & Hardening

This project prioritizes security by design:

1.  **Policy Guards**:
    *   **Input/Output Redaction**: `PolicyGuard` scans for secrets (API keys, PII) and masks them before they reach the LLM or the user.
    *   **Prompt Injection**: Scans for jailbreak attempts.
2.  **Path Confinement**:
    *   File tools use `safe_join` to prevent path traversal attacks (e.g., accessing `../../etc/passwd`).
3.  **Scope Guard**:
    *   A dedicated classifier rejects off-topic queries (e.g., "Write python code for a flask app") before they enter the main graph.
4.  **Audit Logging**:
    *   Security-relevant events are logged to `data/audit.jsonl`.

---

## 🔌 Capabilities & Tools

### Search Providers
The agent supports multiple search backends, configurable via `.env`:
*   **Tavily** (`SEARCH_PROVIDER=tavily`): Optimized for LLM agents.
*   **SerpAPI** (`SEARCH_PROVIDER=serpapi`): Google Search results.

### Toolset
*   **Vision**: `analyze_image` (GPT-4o Vision) for understanding image assets.
*   **Video**: `generate_video` (Remotion) for programmatic video creation (promo clips, social videos, animated content).
*   **Generation**: hooks for `generate_social_content` and `generate_media`.
*   **Global Knowledge System**: Context-aware injection of static knowledge (Branding, Compliance, Design) via `KnowledgeRouter`.
*   **Knowledge Governance**: Strict Manifest-driven routing logic (`KNOWLEDGE_MANIFEST.md`) ensuring content safety and conflict resolution.
*   **Image Optimization**: Automatic application of "Nano Banana" styling for image generation.
*   **Scheduling**: `schedule_post` for calendar management.

---

## 🚀 Usage

### Installation
```bash
# 1. Install dependencies
pip install -e .

# 2. Setup Env
cp .env.example .env
# Set OPENAI_API_KEY, TAVILY_API_KEY (or SERPAPI_API_KEY)
```

### Key Commands
| Command | Action |
|---------|--------|
| `/project <name>` | Switch contexts (isolated memory/files). |
| `/ingest <text>` | Feed knowledge into RAG. |
| `/memory` | Inspect what the agent currently "knows". |
| `/usage` | Check your token limits and costs. |
| `/context` | Debug view of current state token count. |

### Debugging
*   **Gateway Logs**: All LLM interactions (prompts/responses) are logged to `data/llm_gateway.log` for inspection.
*   **Memory Cleaning**: Run `python scripts/clean_memories.py` to purge bad memories.
*   **Total Reset**: Run `.\scripts\hard_reset.ps1` to wipe all data and start fresh as a brand-new app.

---

## 🔄 Development Workflow

### Testing
We use `pytest` for unit and integration testing.
```bash
# Run all tests
pytest tests/

# Run specific suite
pytest tests/test_integration_graph.py
pytest tests/test_workflow.py
pytest tests/test_memory_gates.py
```

### Adding Prompts
Prompts are located in `prompts/`. Do not hardcode strings in Python.
1. Create `prompts/my_feature.md`.
2. Register it in `app/prompt_compiler.py`.
3. Use `builder.build("my_feature")`.

---

## 📚 Documentation Index
Detailed documentation is available in the `docs/` directory:

*   **Getting Started**:
    *   [User Manual](docs/user_manual.md) - For end-users.
    *   [Developer Onboarding](docs/developer_onboarding.md) - For new contributors.
    *   [Configuration Reference](docs/configuration.md) - Environment variables deep-dive.

*   **Architecture & Logic**:
    *   [Architecture Specification](docs/ARCHITECTURE_SPECIFICATION.md) - Deep dive into all "Logics".
    *   [Visual Flow Diagrams](docs/FLOW_DIAGRAMS.md) - State & Data flowcharts.
    *   [Project Structure](docs/project_structure.md) - Codebase map.
    *   [Core Workflow](docs/core_workflow.md) - State machine node details.
    *   [Memory System](docs/memory_system.md) - FAISS & Organic Memory internals.

*   **Integrations**:
    *   [API Services](docs/api_services.md) - OpenAI, KIE, Search.
    *   [Tools & Providers](docs/tools_and_providers.md) - Tool definitions.
    *   [Prompt Architecture](docs/prompt_architecture.md) - Templating system.
    *   [Security](docs/security.md) - Policy & Confinement.
    *   [Testing Strategy](docs/testing.md) - CI/Test patterns.

---

## License
MIT
