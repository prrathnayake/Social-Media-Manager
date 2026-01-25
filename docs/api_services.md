# API Integrations & Services

The agent relies on several external APIs for intelligence, creation, and research. This document details how each service is configured, authenticated, and utilized within the codebase.

## 1. OpenAI (Intelligence & Embeddings)

**Service**: [OpenAI API](https://platform.openai.com/)
**Configuration**: `app/config.py`, `app/llms.py`

### Usage
*   **LLM (Chat)**: We use a tiered model system to optimize for cost vs. capability.
    *   **T0/Utility** (`OPENAI_UTILITY_MODEL`): Defaults to `gpt-4o-mini`. Used for fast tasks like classification (`ScopeGuardian`), routing, and summarization. Temperature = 0.
    *   **T1/Standard** (`OPENAI_MODEL`): Defaults to `gpt-4o`. Used for synthesis (`FactSynthesizer`), general conversation, and tool usage. Temperature = 0.4.
    *   **T2/High-Reasoning**: Used for complex `build_prompt` logic. Temperature = 0.7.
*   **Embeddings (RAG)**:
    *   **Model**: `text-embedding-3-small`.
    *   **Dimension**: 1536.
    *   **Usage**: Generates vectors for ingested knowledge in `app/rag.py`.

### Configuration
Set via `.env`:
```bash
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o
OPENAI_UTILITY_MODEL=gpt-4o-mini
```

---

## 2. KIE.ai / Nano Banana Pro (Image Generation)

**Service**: [KIE.ai](https://kie.ai) (Nano Banana Pro Model)
**Implementation**: `app/tools/nano_banana.py`

### Workflow
The agent uses an async-polling pattern to generate images:
1.  **Job Creation**: POSTs to `https://api.kie.ai/api/v1/jobs/createTask` with the prompt and aspect ratio.
2.  **Polling**: Checks `recordInfo` every few seconds until status is `success`.
3.  **Download**: The resulting image URL is downloaded and saved to `data/assets/<task_id>.png`.
4.  **Local Path**: The agent returns the *local* file path to the user/tool, ensuring assets are self-contained.

### Configuration
Set via `.env`:
```bash
KIE_API_KEY=...
```

### Usage Controls
*   **Cost**: Each generation counts as 1 `IMAGE_JOB` unit in `UsageGuard`.
*   **Safety**: If the prompt is inappropriate, the API may return a failure code which acts as a filter.

---

## 3. Search Providers (Web Research)

**Service**: Pluggable (Tavily or SerpAPI)
**Implementation**: `app/tools/search_providers.py`

### Supported Backends

#### A. Tavily (Default)
*   **Purpose**: "Search for Agents". Returns clean, parsed context without ads/clutter.
*   **Best For**: `research_gate` and extracting facts.
*   **Config**: `SEARCH_PROVIDER=tavily` and `TAVILY_API_KEY=...`

#### B. SerpAPI (Google Search)
*   **Purpose**: Raw access to Google results.
*   **Best For**: Finding specific URLs, maps, or news items.
*   **Config**: `SEARCH_PROVIDER=serpapi` and `SERPAPI_API_KEY=...`

### Implementation Detail
The `get_search_provider()` factory reads the config and instantiates the correct class. Both implement a common `search(query)` interface, allowing the rest of the agent to remain agnostic to the backend.
