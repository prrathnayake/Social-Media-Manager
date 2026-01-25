# Project Structure & Codebase Overview

This document provides a map of the file system to help developers navigate the codebase. The project follows a modular, feature-based architecture.

## 📁 Directory Layout

```text
SMA/
├── agents/             # Legacy/Alternative agent wrappers
│   └── scheduler.py    # (Deprecated) Old scheduler logic
├── app/                # ➤ CORE APPLICATION LOGIC
│   ├── graph.py        # The "Brain": LangGraph workflow definition
│   ├── processor.py    # LLM decision logic (Controller, Gates, Raters)
│   ├── prompt_compiler.py # Dynamic prompt building engine
│   ├── rag.py          # Vector Database & RAG interface
│   ├── usage.py        # Token counting & Quota management
│   ├── security.py     # Path confinement & cryptography
│   ├── llm_controller.py # THE GATEWAY: Central async choke point for ALL LLM calls
│   └── tools/          # Tool Implementations
│       ├── core.py         # Basic tools (calc, etc)
│       └── vision.py       # Image analysis tools
├── data/               # ➤ LOCAL DATA STORAGE (gitignored)
│   ├── projects/       # Per-project data isolation
│   │   └── _default/     
│   │       ├── project.sqlite3  # Organic Memory DB
│   │       └── vector_store/    # FAISS Index
│   └── prompts.log     # Debug log of all compiled prompts
├── docs/               # ➤ DOCUMENTATION
│   ├── core_workflow.md
│   ├── memory_system.md
│   └── ...
├── memory/             # ➤ DATABASE LAYER
│   └── core.py         # SQLite connection & Schema management
├── prompts/            # ➤ PROMPT TEMPLATES (.md files)
│   ├── default/        # Core system prompts (Identity, Workflow)
│   ├── shared/         # Reusable blocks (Constraints, Formats)
│   └── components/     # Feature-specific prompts
├── scripts/            # ➤ UTILITY SCRIPTS
│   ├── clean_memories.py # Admin tool to purge bad memories
│   ├── clean_repo.ps1    # (Safe) Clear caches/logs/temp files
│   └── hard_reset.ps1    # (DANGER) TOTAL data wipe (Memory, History, Logs)
├── tests/              # ➤ TEST SUITE (Unit, Integration, and Live E2E)
│   ├── live/                # Live E2E Scenario infrastructure
│   │   ├── runner.py        # Scenario replayer
│   │   └── scenarios/       # YAML scenario files
│   ├── test_workflow.py     # Graph logic tests
│   ├── test_memory_gates.py # Validation tests
│   └── ...
├── agent.py            # ➤ ENTRY POINT (CLI Runner)
├── requirements.txt    # Python dependencies
└── .env                # Secrets (API Keys)
```

## 🧩 Key Module Relationships

### 1. The Execution Stack
*   **`agent.py`**: Initializes the CLI loop.
*   **`app/graph.py`**: Defines the nodes (`build_prompt`, `generate`).
*   **`app/llms.py`**: Configures the LLM tiers (T0/T1/T2).
*   **`app/processors.py`**: Handles specific cognitive tasks (Deciding, Rating).

### 2. The Data Stack
*   **`app/rag.py`**: Wraps FAISS for "Search".
*   **`memory/core.py`**: Wraps SQLite for "Storage".
*   **`app/graph.py`**: Orchestrates loading these into the `State`.

### 3. The Security Stack
*   **`app/policy/`**: Guards inputs/outputs against leakage.
*   **`app/scope.py`**: Guards against off-topic usage.
*   **`app/usage.py`**: Guards against excessive API costs.
