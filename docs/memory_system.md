# Memory System

## Overview
The Social Media Agent uses a **Dual-Layer Organic Memory System** to simulate long-term learning and context retention.
The system mimics human memory by "forgetting" unimportant details while "learning" stable facts and preferences over time.

## Architecture

### 1. Project-Scoped Memory
*   **Purpose**: Stores facts, decisions, and content specific to a single project.
*   **Storage**: `data/projects/<project_id>/project.sqlite3`
*   **Index**: FAISS Vector Index in `data/projects/<project_id>/memory_faiss/`
*   **Examples**: "Brand color is Red", "Audience is Gen-Z", "Post uploaded to Instagram".

### 2. Global User Memory (NEW)
*   **Purpose**: Stores user preferences and traits shared across ALL projects.
*   **Storage**: `data/users/<user_id>/global.sqlite3`
*   **Index**: FAISS Vector Index in `data/users/<user_id>/memory_faiss/`
*   **Examples**: "I prefer formal tone", "Never use emojis", "My name is Alice".

### 3. Short-Term Context
*   **Recent History**: Last 10-15 messages (SQLite `messages` table).
*   **Rolling Summary**: LLM-generated summary of the conversation so far (SQLite `summaries` table).
*   **Pinned Memories**: User-pinned notes (High priority injection).

## Data Flow

### Collection & Learning
1.  **Conversation**: User interacts with the agent.
2.  **Rate Memory Node**: At the end of an execution cycle, `MemoryRater` (LLM) analyzes the turn.
3.  **Classification**: The `MemoryRater` extracts potential memories and classifies them:
    *   **Scope**: `GLOBAL` (User Preference) or `PROJECT` (Task Detail).
    *   **Importance**: 1-5 Scale.
    *   **Type**: Fact, Preference, Brand Rule, Decision.
4.  **Persistence**:
    *   High importance (3+) memories are written to the appropriate SQLite DB and FAISS index.

### Retrieval (Injection)
When the agent needs context (`gather_context_node`), it queries **BOTH** layers:
1.  Scans **Global Memory** for relevant user preferences.
2.  Scans **Project Memory** for relevant project facts.
3.  Combines them into the system prompt:
    ```
    GLOBAL PREFERENCES:
    - User prefers formal tone.
    
    PROJECT CONTEXT:
    - Campaign goal is Q1 Sales.
    ```

## Storage Schema (`organic_memories`)
Both Global and Project DBs share the same schema:

| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | INTEGER | Primary Key |
| `content` | TEXT | The learnt fact/memory text |
| `scope` | TEXT | 'PROJECT' or 'GLOBAL' |
| `source` | TEXT | 'user' (explicit) or 'agent' (learnt) |
| `is_active` | BOOLEAN | Soft delete flag |

## Manual Management
Users can manage memory via CLI or Chat commands:
*   `/memory status`: View memory stats.
*   `Forget "..."`: Soft deletes a memory.
*   `Pin "..."`: Forces a memory to always stay in context.
