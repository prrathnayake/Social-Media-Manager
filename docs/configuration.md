# ⚙️ Configuration Reference

The agent is highly configurable via environment variables (usually set in `.env`). This document details every available setting.

## 1. Credentials (Required)

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | **Required**. Key for LLM and Embedding services. |
| `KIE_API_KEY` | Key for Nano Banana (Image Generation). |
| `TAVILY_API_KEY` | Key for Tavily Search (if `SEARCH_PROVIDER=tavily`). |
| `SERPAPI_API_KEY` | Key for Google Search (if `SEARCH_PROVIDER=serpapi`). |
| `ENCRYPTION_KEY` | 32-byte key for encrypting organic memories (optional). |

## 2. Models & Intelligence

| Variable | Default | Purpose |
|----------|---------|---------|
| `OPENAI_MODEL` | `gpt-4o` | **T1/Main Model**. Used for chatting, tool calling, and synthesis. |
| `OPENAI_UTILITY_MODEL` | `gpt-4o-mini` | **T0/Utility Model**. Used for routing, classification, and summarization. Fast/Cheap. |
| `OPENAI_STRONG_MODEL` | `gpt-4o` | **T2/Strong Model**. Used for Strategy, High-Stakes Publishing. Supports `o1`. |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | **RAG Model**. Used to vectorize documents. |
| `CHAT_TEMPERATURE` | `0.4` | Creativity for main chat. Lower = more precise, Higher = more creative. |
| `UTILITY_TEMPERATURE` | `0` | Creativity for utility tasks. Must be 0 for deterministic routing. |

## 3. Cost Control & Budgets

| Variable | Default | Description |
|----------|---------|-------------|
| `MAX_STRONG_CALLS` | `1` | Max T2 calls allowed per turn before downgrading to T1. |
| `MAX_STRONG_TOKENS` | `10000` | Max tokens for T2 usage per turn (safety cap). |
| `ENABLE_T0_CACHE` | `true` | If true, caches T0 prompts (like routing) in RAM to save costs. |

## 4. Storage & Paths

| Variable | Default | Description |
|----------|---------|-------------|
| `DATA_DIR` | `data/projects` | Root folder for user data (SQLite DBs). |
| `ASSETS_DIR` | `data/assets` | Where generated images/PDFs are saved. |
| `KNOWLEDGE_DIR` | `data/knowledge` | Staging area for RAG files (optional). |

## 5. Tuning & Behavior

| Variable | Default | Impact |
|----------|---------|--------|
| `SEARCH_PROVIDER` | `tavily` | Switch between `tavily` (Agentic) or `serpapi` (Google). |
| `RECENT_TURNS` | `12` | Size of the sliding context window (number of messages). |
| `SUMMARY_TRIGGER_CHARS` | `12000` | When conversation exceeds this length, a summary reduces it to ~500 chars. |
| `RAG_CHUNK_SIZE` | `1000` | Token size for document splitting. |
| `RAG_CHUNK_OVERLAP` | `200` | Overlap between chunks to preserve context at boundaries. |
| `MAX_TOOL_LOOPS` | `2` | Safety limit to prevent the agent getting stuck calling tools. |
| `PRIVACY_MODE` | `true` | If true, sensitive prompts are redacted in logs. |
| `LLM_MOCK_MODE` | `false` | If true, uses static mock responses. Set to `false` for live AI. |
| `LOG_LLM_PAYLOADS` | `false` | If true, logs full JSON payloads of LLM requests/responses to `data/llm_gateway.log` for debugging. |

## 6. Usage Limits (Hardcoded in `app/usage.py`)
*Note: These are currently defined in Python, not `.env`, but are key configuration points.*

*   **Free Tier**: 100 Work Units / Day.
*   **Pro Tier**: 1000 Work Units / Day.
*   **Costs**:
    *   Research Run: 5 Units
    *   Image Gen: 5 Units
    *   Chat Turn: 1 Unit
