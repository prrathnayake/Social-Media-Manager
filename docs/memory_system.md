# Memory System Architecture

The Social Media Agent utilizes a hybrid memory architecture that combines explicit database storage (SQLite) with semantic search (FAISS) to maintain context and personalized knowledge over time.

## 1. Organic Memory (SQLite)

**File**: `memory/core.py`, `app/processors.py`

Organic memory represents the "facts" and "preferences" the agent learns about the user through conversation. Unlike the raw chat history, these are structured, verified snippets of information.

### Structure
Stored in the `organic_memories` table:
*   `content`: The textual fact (e.g., "User prefers dark mode layouts").
*   `type`: usually `fact` or `decision`.
*   `confidence`: A score (0.0-1.0) indicating certainty.
*   `is_active`: Boolean flag for soft deletion.

### The Extraction Loop
1.  **Passive Extraction**: At the end of every *successful* execution turn (`EXECUTE` mode), the `rate_memory_node` runs.
2.  **LLM Extraction**: It analyzes the user's last message to find new preferences.
3.  **Hard Gating**: The `MemoryRater` processor applies strict validation before saving:
    *   **Allowlist Key Check**: Must map to a known domain (e.g., `design_preference`, `schedule_constraint`).
    *   **Blocklist Filter**: Rejects transient languages like "I think", "maybe", "Option A", "User chose".
    *   **Source Verification**: Ensures the fact is actually supported by the user's text (anti-hallucination).

### Solving the Context Limit
Organic memory operates as the solution to the "Context Window" problem:

1.  **Signal vs. Noise**: Standard chat history is 90% conversational noise. Organic memory extracts the 10% signal (facts), compressing gigabytes of chat into kilobytes of structured data.
2.  **Retrieval, Not Re-reading**: Instead of re-reading the entire history (expensive), the agent uses semantic search to find only the specific constraint relevant to the current task.
3.  **Cross-Session Continuity**: Since memories are stored in the database, the agent "remembers" your brand colors or scheduling preferences even if you start a completely new chat session weeks later.

## 2. RAG System (FAISS)

**File**: `app/rag.py`

The Retrieval-Augmented Generation (RAG) system allows the agent to ingest and recall large external documents (brand guides, PDFs, text files).

### Ingestion
Using the `/ingest` or `/ingest_file` commands:
1.  Text is split into chunks (RecursiveCharacterTextSplitter).
2.  Embeddings are generated using OpenAI's `text-embedding-3-small`.
3.  Vectors are stored locally in a FAISS index (`data/projects/<name>/vector_store`).

### Retrieval
During the **Research** or **Planning** phases:
1.  The agent formulates a query.
2.  The RAG system retrieves the top-k most similar chunks (Top-K=3 or 5).
3.  These chunks are injected into the system prompt context as `retrieved_docs`.

## 3. Ephemeral Context (Short-Term)

The `State` object (LangGraph) holds the immediate conversation history (`messages` list).
*   **Window**: Typically the last N turns + summary.
*   **Summary**: A running summary is maintained to compress older history to save tokens.

## 4. Usage & Debugging
*   **View Memories**: `/memory` prints active organic memories.
*   **Clean Memories**: `scripts/clean_memories.py` can be used to purge polluted entries.
