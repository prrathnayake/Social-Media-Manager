# Memory System Architecture

The Social Media Agent utilizes a hybrid memory architecture that combines explicit database storage (SQLite) with semantic search (FAISS) to maintain context and personalized knowledge over time.

## 1. Organic Memory (SQLite)

**File**: `memory/core.py`, `app/processors.py`, `app/memory_resolver.py`

Organic memory represents the "facts" and "preferences" the agent learns about the user through conversation. Unlike the raw chat history, these are structured, verified snippets of information. Uses `app/memory_resolver.py` to dynamically fetch strict rules and preferences from SQLite at runtime.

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

### Knowledge Promotion
The system also actively "promotes" critical information found in RAG documents into Organic Memory.
1.  **Mechanism**: When the `MemoryRater` analyzes a turn, it looks at both the user's message AND the retrieved RAG context.
2.  **Promotion**: If a RAG document contains a high-value fact (e.g., "System uses AES-128") that is relevant to the active conversation, it is saved as a specific `fact` with `source='rag'`.
3.  **Benefit**: This "caches" critical documentation into the agent's immediate memory, reducing reliance on probabilistic RAG retrieval for core constraints.

### Solving the Context Limit
Organic memory operates as the solution to the "Context Window" problem:

1.  **Signal vs. Noise**: Standard chat history is 90% conversational noise. Organic memory extracts the 10% signal (facts), compressing gigabytes of chat into kilobytes of structured data.
2.  **Retrieval, Not Re-reading**: Instead of re-reading the entire history (expensive), the agent uses semantic search to find only the specific constraint relevant to the current task.
3.  **Cross-Session Continuity**: Since memories are stored in the database, the agent "remembers" your brand colors or scheduling preferences even if you start a completely new chat session weeks later.

## 2. RAG System (FAISS)

**File**: `app/rag.py`

The Retrieval-Augmented Generation (RAG) system allows the agent to ingest and recall large external documents (brand guides, PDFs, text files).

### The Vector Vectorization Workflow
The RAG system is fully automated. When you provide data via `/ingest`:

1.  **Vectorization**:
    *   The text is sliced into 500-token chunks.
    *   Each chunk is passed to OpenAI's `text-embedding-3-small` model.
    *   The model returns a 1536-dimensional vector (a list of floating point numbers) representing the *semantic meaning* of that text.

2.  **Storage (FAISS)**:
    *   These vectors are saved into a local FAISS (Facebook AI Similarity Search) index file.
    *   Unlike a standard database, FAISS is optimized to calculate the "distance" between vectors at lightning speed.

3.  **Semantic Retrieval**:
    *   When the agent builds a prompt (e.g., in `gather_context_node`), it converts the user's current question into a vector.
    *   It asks FAISS: *"Find the 3 chunks in the database that are geometrically closest to this question vector."*
    *   **Result**: Even if you don't use exact keywords, the system finds the relevant rules (e.g., query "logo rules" matches document context "Brand Mark Guidelines").

4.  **Prompt Injection**:
    *   The raw text of these 3 chunks is pulled and inserted into the `{{retrieved_docs}}` variable of the system prompt.
    *   The LLM reads this "Cheat Sheet" before answering, effectively hallucinating less and adhering to your specific docs.

5.  **Lifecycle Management**:
    *   **Creation**: vectors are created on `/ingest`.
    *   **Deletion**: Deleting the `data/projects/<name>/vector_store` folder resets the brain. Currently, meaningful individual deletion requires a re-index.

## 3. Ephemeral Context (Short-Term)

The `State` object (LangGraph) holds the immediate conversation history (`messages` list).
*   **Window**: Typically the last N turns + summary.
*   **Summary**: A running summary is maintained to compress older history to save tokens.

## 4. Usage & Debugging
*   **View Memories**: `/memory` prints active organic memories.
*   **Clean Memories**: `scripts/clean_memories.py` can be used to purge polluted entries.
