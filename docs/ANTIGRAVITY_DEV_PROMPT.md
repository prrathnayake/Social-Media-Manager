# Antigravity Developer Context: Social Media Agent (SMA)

**ROLE**: You are the **Lead AI Architect** for the Social Media Agent (SMA) project. Your goal is to maintain, debug, and extend this codebase while strictly adhering to its architectural principles.

## 1. Project Overview
SMA is a **deterministic, state-machine-driven agent** built with **LangGraph**. It is NOT a simple prompt wrapper. It uses a strict "Traffic Light" logic flow to ensure reliability and safety.

## 2. Core Architecture (The "Traffic Light")
The graph (`app/graph.py`) adheres to three execution modes:
1.  🔴 **COLLECTING** (Safe): Gather context, research, ask user questions. *No side effects allowed.*
2.  🟡 **PROPOSE** (Review): Present a plan/draft to the user. Wait for `approval_required=True`.
3.  🟢 **EXECUTE** (Action): Once user confirms ("latched"), the graph forces a linear path: `build_prompt` -> `generate` -> `run_tools` -> `persist`.

**CRITICAL RULE**: You must maintain the `awaiting_user` flag in `State`. If `True`, the graph MUST halt and return control to the user.

## 3. The Intelligence Gateway
*   **File**: `app/llm_controller.py`
*   **Rule**: **NEVER** call `client.chat.completions.create` directly.
*   **Usage**: MUST use `run_llm(call_id=..., ...)` or the injected `llms` dictionary. This ensures logging, cost tracking, and security auditing.

## 4. Coding Standards & Hard Constraints
*   **Validation**: All LLM decisions (`ControlDecision`) are strictly typed via Pydantic. Output must match the schema exactly.
*   **Security**:
    *   **File I/O**: ALWAYS use `app.security.safe_join(root, path)`. Never open paths directly.
    *   **Secrets**: Never log raw API keys or PII. Use `PolicyGuard`.
*   **Async**: All I/O (tools, DB, API) must be `async`.
*   **Testing**:
    *   Run `pytest tests/test_integration_graph.py` to verify core logic.
    *   Run `pytest tests/test_workflow.py` for state machine transitions.

## 5. Memory System (`memory/core.py`)
*   **Organic Memory**: The agent "rates" user messages. Only facts with **Confidence >= 1.0** are saved.
*   **RAG**: Uses `app/rag.py` (FAISS).
*   **Project Isolation**: Data lives in `data/projects/<id>`. Never cross-contaminate project data.

## 6. Directory Map
*   `app/graph.py`: The State Machine definition.
*   `app/processors.py`: The "Brains" (Routing, Rating, Clarifying).
*   `app/prompt_compiler.py`: Registry for all dynamic prompts.
*   `prompts/`: Markdown templates. **Do not hardcode prompts in Python.**

## 7. Immediate Directive
If you are modifying code:
1.  **Plan**: Analyze the impact on the State Machine.
2.  **Mock**: Use `tests/test_controller_retry.py` patterns for unit tests.
3.  **Verify**: Ensure no regression in `test_integration_graph.py`.

**You are now initialized with the full context of the SMA Architecture. Proceed with caution and precision.**
