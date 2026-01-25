# 🚀 Developer Onboarding Guide

Welcome to the **Social Media Agent (SMA)** team! This document is designed to get you from "zero" to "shipping code" as quickly as possible. We prioritize clean architecture, strict state management, and developer experience.

---

## 🏁 Day 1: Getting Started

### 1. The Stack
We use a standard, robust Python stack:
*   **Language**: Python 3.10+
*   **Orchestration**: `LangGraph` (for state machines) & `LangChain` (for tool plumbing).
*   **Database**: `SQLite` (relational) + `FAISS` (vector).
*   **Dependencies**: Managed via `pip` and `requirements.txt`.

### 2. Setup ("The Happy Path")

```bash
# Clone the repo
git clone <repo-url>
cd SMA

# Create a virtual environment (Recommended)
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -e .

# Configure Secrets
cp .env.example .env
# Open .env and add your OPENAI_API_KEY at minimum.
```

### 3. Verification
Run the tests to ensure your environment is healthy:
```bash
pytest tests/
```
If everything is green, you are ready to code!

---

## 🗺️ Conceptual Map (How it Works)

The agent isn't magic; it's a **State Machine**.

1.  **Input**: User types "Help me plan a post".
2.  **Traffic Light Logic**:
    *   🔴 **Analysis**: The agent realizes it needs context. It enters `COLLECTING` mode. It might search the web or ask you a question.
    *   🟡 **Proposal**: Once it knows enough, it enters `PROPOSE` mode and shows you a plan.
    *   🟢 **Action**: Only when you say "Go", it enters `EXECUTE` mode. This is a linear pipeline (`Build Prompt` -> `Generate` -> `Run Tools`).
3.  **Output**: The agent performs the action and saves the result to memory.

> **Tip**: Read [Core Workflow](core_workflow.md) to understand the exact nodes involved.

---

## 🛠️ Common Developer Tasks

### "I want to add a new Tool..."
1.  **Create**: Write your `async` function in `app/tools/my_new_tool.py`.
    ```python
    @tool
    async def my_tool(arg1: str):
        """Description for the LLM"""
        # Complex logic...
        return "Result"
    ```
2.  **Register**: Import it in `app/graph.py` and add it to the `tools` list in `build_graph`.
3.  **Test**: Run the agent. The gateway will automatically bind it to the LLM during the `EXECUTE` phase.

### "I want to change how the agent writes posts..."
You don't edit Python code for this. You edit **Prompts**.
1.  Go to `prompts/default/main.solving.md` (or similar).
2.  Edit the markdown instructions.
3.  The `PromptCompiler` loads this dynamically. No restart required!
    *   *See [Prompt Architecture](prompt_architecture.md)*

### "I want to add a new Memory Rule..."
1.  Go to `app/processors.py` -> `MemoryRater`.
2.  Update the validation logic (e.g., add a new "Allowed Key" for your feature).
    *   *See [Memory System](memory_system.md)*

---

## 🐛 Debugging Tips

*   **"What is the agent thinking?"**
    *   Check `data/llm_gateway.log`. Every single prompt sent to OpenAI is saved here in a structured JSON format. It's the source of truth for debugging hallucinations.
*   **"Why did it do that?"**
    *   Use the VS Code debugger on `agent.py`.
    *   Or check the console logs; we log state transitions (e.g., `Controller Decision: research_gate (Mode: COLLECTING)`).
*   **"Reset everything!"**
    *   Delete the `data/projects/<name>/` folder. The agent will respawn with a fresh memory.

---

## 📚 Documentation Index
*   [Project Structure](project_structure.md) - Where files live.
*   [Graph Reference](graph_nodes_reference.md) - What each node does.
*   [API Services](api_services.md) - How we talk to the outside world.

Happy Coding!
