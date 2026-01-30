# Agent Node Logic Reference

This document provides a detailed technical breakdown of each node in the `Social-Media-Manager` agent graph, explaining its purpose, specific code logic, and how it manipulates the graph state.

---

## 1. Scope & Entry Points

### `scope_node`
*   **Purpose**: First line of defense to categorize user input and block irrelevant requests.
*   **Logic**:
    1.  Checks if intent is already confirmed (e.g., via "LATCH" mechanism). If so, passes through.
    2.  Checks for simple "confirmation" or "approval" keywords (e.g., "yes", "do it") using `is_confirmation()`. If matched, sets `intent_confirmed=True`.
    3.  Runs a keyword heuristic `detect_intent_from_keywords` for fast classification.
    4.  If no keyword match, calls `ScopeGuardian` LLM (`guard.scope`) to classify as `SOCIAL_MEDIA_RELATED`, `AMBIGUOUS`, or `OUT_OF_SCOPE`.
*   **State Updates**: `scope_data`, `intent_confirmed`, `confirmed_intent`.

### `guard_rail_node`
*   **Purpose**: Returns a blocking message if `scope_node` deems the request `OUT_OF_SCOPE`.
*   **Logic**: Static response: "I specialize in social media content. This request seems outside my scope."
*   **State Updates**: `messages`, `answer`.

---

## 2. Context Gathering

### `gather_context_node`
*   **Purpose**: Hydrates the state with relevant information before decision-making.
*   **Logic**: Run 3 parallel threads:
    1.  **RAG**: Searches project documents (`_rag.search`) and Global Knowledge (`_global_rag.search` via `KnowledgeRouter`).
    2.  **Organic Memory**: Searches user preferences (`_organic_memory`) and global memory.
    3.  **DB History**: Fetches conversation summary, recent messages, and pinned memories from `MemoryStore`.
*   **State Updates**: `retrieved_docs`, `organic_memories`, `summary`, `recent`, `pinned_memories`.

---

## 3. The Brain (Routing)

### `control_decision_node`
*   **Purpose**: The central router deciding the "Next Step".
*   **Logic**:
    1.  **Hard Block**: If `awaiting_user` is True, stops execution and routes to `store_answer`.
    2.  **Overrides**: Checks for explicit "approval" words to force `EXECUTE` mode.
    3.  **Domain Detection**: Runs heuristics to detect `creative_domain` (e.g., BRANDING) and `job_type`.
    4.  **Brief Patching**: Updates `domain_brief` with new entity data extracted from user text.
    5.  **LLM Call**: Calls `ControlDecision` LLM (`controller` prompt).
        *   Input: `execution_mode`, `user_message`, `constraints`, `intent_id`.
        *   Output: `next_node`, `execution_mode` (PROPOSE/EXECUTE), `questions`.
    6.  **Validation**: Enforces rules (e.g., cannot jump to EXECUTE without PROPOSE first if approval needed).
*   **State Updates**: `route`, `execution_mode`, `approval_required`, `questions`, `domain_brief`, `creative_domain`.

### `router` (Edge)
*   **Purpose**: Deterministic edge function to enforce the controller's decision or override it for safety.
*   **Logic**:
    1.  **Execute Latch**: If in `EXECUTE` mode, restricts valid targets to the execution pipeline (`build_prompt`, `generate`, etc.) to prevent loops.
    2.  **Skip Logic**: If a target node is in `skip_nodes` list, redirects to the next logical step (Waterfall: Research -> Inspiration -> Control).
    3.  **Safety Net**: Stops infinite clarification loops by forcing execution after 2 attempts.

---

## 4. Research & Planning Loop

### `research_gate_node`
*   **Purpose**: Decides if external research is needed.
*   **Logic**: Calls `ResearchGate` LLM (`pipeline.research_gate`) with current summary and RAG docs.
*   **State Updates**: `needs_research`, `research_queries`, `research_done`.

### `research_collect_node`
*   **Purpose**: Executes the research.
*   **Logic**: Check `needs_research`. If true, runs `make_rag_search_tool` for up to 3 queries found in `research_queries`.
*   **State Updates**: `research_facts` (concatenated search results).

### `synthesize_facts_node`
*   **Purpose**: Cleans up raw research data.
*   **Logic**: Calls `FactSynthesizer` LLM (`pipeline.synthesize`) to condense `research_facts` into `verified_notes`.
*   **State Updates**: `verified_notes`.

### `inspiration_gate_node`
*   **Purpose**: Decides if visual inspiration is needed.
*   **Logic**: Calls `InspirationGate` LLM (`pipeline.inspiration_gate`).
*   **State Updates**: `needs_inspiration`, `inspiration_queries`, `inspiration_done`.

### `inspiration_collect_node`
*   **Purpose**: Searches for visual references.
*   **Logic**: Runs search queries targeted at `site:pinterest.com OR site:behance.net`.
*   **State Updates**: `inspiration_samples`.

### `extract_patterns_node`
*   **Purpose**: Extracts design styles from inspiration.
*   **Logic**: Calls `PatternExtractor` LLM (`pipeline.patterns`) to analyze `inspiration_samples` and output structured `design_patterns`.
*   **State Updates**: `design_patterns`.

---

## 5. Execution Pipeline

### `build_prompt_node`
*   **Purpose**: Compiles the final system prompt for generation.
*   **Logic**:
    1.  Selects `PromptSpec` based on intent (e.g., `media.generate_image` vs `social.generate_post`).
    2.  Gathers all context: Brief, Facts (`verified_notes`), Styles (`design_patterns`), Memories.
    3.  Calls `PromptBuilder.build()` to render the template.
    4.  Appends the compiled prompt as a `HumanMessage` to the message history (context injection).
*   **State Updates**: `messages` (appended), `draft_prompts`.

### `generate_node`
*   **Purpose**: Calls the LLM to generate the final artifact.
*   **Logic**:
    1.  Calls `run_llm` with the compiled message stack.
    2.  Binds tools (`_tools`) to the model.
    3.  Appends the model response (`AIMessage`) to graph state.
*   **State Updates**: `messages` (appended), `answer` (if no tool calls).

### `run_tools_node`
*   **Purpose**: Executes tools requested by the model.
*   **Logic**:
    1.  **Domain Guard**: Checks if the tool is allowed in the current `creative_domain` (Policy check).
    2.  **Mode Guard**: Checks if the tool is `SAFE` (read-only) or requires `EXECUTE` mode.
    3.  Executes the tool via `.ainvoke()`.
    4.  Returns `ToolMessage` results.
*   **State Updates**: `messages` (tool outputs appended).

### `qa_gate_node`
*   **Purpose**: Validates the generated output.
*   **Logic**: Calls `QualityGate` LLM (`pipeline.qa`) to check if the answer meets the user's needs. If "Fail", sets `approval_required=True` to force user review.
*   **State Updates**: `execution_mode`, `approval_required`, `answer` (on failure).

---

## 6. Communication & Finalization

### `conversation_node`
*   **Purpose**: Handles interactions that are just chitchat (no task).
*   **Logic**: Calls `run_llm` with `conversation.respond` prompt.
*   **State Updates**: `messages`, `answer`.

### `task_clarify_node`
*   **Purpose**: Asks specific questions to clarify ambiguous intent.
*   **Logic**: Calls `run_llm` with `conversation.clarify` prompt.
*   **State Updates**: `messages`, `answer`.

### `store_answer_node`
*   **Purpose**: normalize the state.
*   **Logic**: Passthrough node.

### `persist_node`
*   **Purpose**: Saves the conversation state to the database.
*   **Logic**: (Placeholder) Hooks into `MemoryStore` to commit the new turn.

### `rate_memory_node`
*   **Purpose**: Learns from the interaction (Organic Memory).
*   **Logic**:
    1.  **Gate**: Runs in `EXECUTE` or `COLLECTING` mode.
    2.  Calls `MemoryRater` (`memory.extract`) to find user preferences/facts in the text.
    3.  Validates candidates against `DOMAIN_ALLOWED_KEYS`.
    4.  Adds valid memories to `_organic_memory` store.
*   **State Updates**: `organic_memory` (side effect).

### `maybe_summarize_node`
*   **Purpose**: Compresses history to stay within token limits.
*   **Logic**: Checks if total char count > `_summary_trigger_chars`. If so, runs `summarize` chain.
*   **State Updates**: `summary`, `messages` (truncated).
