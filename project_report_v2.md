# Social Media Agent (SMA) Project Report v2

## 1. Executive Summary
The **Social Media Agent (SMA)** is a sophisticated, modular CLI-based AI assistant designed to automate social media workflows. Unlike simple chatbots, it employs a **stateful agentic architecture** (using LangGraph) to maintain long-running context, manage project-specific memory, and orchestrate specialized tools for content creation and media generation.

## 2. Technical Architecture Breakdown

### 2.1 Core Orchestration (LangGraph)
The heart of the system is `app/graph.py`, which implements a **Cyclic State Graph**.
-   **State Machine**: The agent is not a simple linear chain but a graph with the following nodes:
    1.  `retrieve`: Fetches relevant context (RAG + Organic Memory).
    2.  `load_memory`: Loads short-term history and conversation summaries.
    3.  `respond`: The main LLM decision point. It can decide to answer directly or call tools.
        -   *Looping Mechanism*: If the LLM calls a tool, the graph cycles back to `respond` with the tool output, allowing multi-step reasoning (up to `MAX_TOOL_LOOPS` times).
    4.  `persist`: Saves the interaction to SQLite.
    5.  `summarize`: Asynchronously compresses conversation history into a rolling summary if it exceeds a token threshold.

### 2.2 Memory Systems (`memory/core.py`)
The project implements a multi-tiered memory architecture:
-   **Short-term Memory**: Recent messages (configurable, default 12 turns) are fed directly into the context window.
-   **Long-term Summary**: A rolling summary of the conversation is maintained in the `summaries` table to preserve context indefinitely without blowing up context windows.
-   **Organic Memory**: A dedicated `organic_memories` table stores specific facts (e.g., "User prefers dark mode"), which are retrieved semantically.
-   **Knowledge Base (RAG)**: Project-specific documents ingested via `/ingest` are stored in a FAISS vector index for retrieval.

## 3. Tool Analysis

### 3.1 Nano Banana Pro (`tools/nano_banana.py`)
This is a **custom API integration** for image generation, not a mock.
-   **Endpoint**: `https://api.kie.ai/api/v1/jobs`
-   **Workflow**:
    1.  **Async Job Creation**: Sends a `createTask` request with prompt and aspect ratio.
    2.  **Polling**: Implements an intelligent polling loop (`/recordInfo`) to check job status.
    3.  **Download**: Upon success, it downloads the remote image asset to the local `data/assets` directory.
-   **Configuration**: Requires `KIE_API_KEY` in `.env`.

### 3.2 Content Generator (`agents/content_generator.py`)
-   **Templating Engine**: Merges 3 context layers to generate prompts:
    1.  **Platform Templates**: Base structure for Tweets/IG posts.
    2.  **User Preferences**: Stored style guides (Tone, Hashtags).
    3.  **Active Context**: Specific instructions from the current user query.

## 4. Configuration & Deployment

### 4.1 Environment Setup (`app/config.py`)
The application is 12-factor app compliant, controlled via `.env` variables:
-   **LLM**: `OPENAI_API_KEY`, `OPENAI_MODEL` (default: `gpt-4o-mini`).
-   **Image Gen**: `KIE_API_KEY`.
-   **Storage**: `DATA_DIR` isolates all state (DBs, assets) to one folder, making backups easy.
-   **Tuning**: `recent_turns`, `summary_trigger_chars` allow performance/cost tuning.

### 4.2 File Structure Analysis
```text
SMA/
├── agent.py                 # CLI Entry point
├── app/
│   ├── graph.py             # LangGraph state machine definition
│   ├── config.py            # Pydantic settings management
│   └── cli.py               # Rich-based UI & Command Loop
├── memory/
│   └── core.py              # SQLite CRUD & Schema definitions
├── tools/
│   ├── nano_banana.py       # REAL Image Gen API Client
│   └── social_platforms.py  # MOCK Social Media Posting
└── data/                    # Runtime storage (GitIGnored)
```

## 5. Critical Findings
1.  **Real vs Mock**: The image generation tool (`nano_banana.py`) is fully implemented and connects to a real external API (`kie.ai`), whereas the social media posting tools (`social_platforms.py`) are currently **simulated** with sleep timers.
2.  **Robustness**: The app features a `verify_agent.py` script for end-to-end testing and a `requirements.txt` with pinned versions for stability.
3.  **Extensibility**: The LangGraph architecture means adding new capabilities (e.g., a "Research" agent) involves just adding a node/tool to the graph without rewriting the core loop.
