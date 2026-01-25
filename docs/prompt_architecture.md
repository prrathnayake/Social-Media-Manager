# Prompt Architecture

The agent avoids hardcoded prompt strings. Instead, it uses a dynamic, file-based prompt compiler system that allows for modular reuse, validation, and easier editing.

## 1. Core Components

### `PromptSpec`
A data class defining the "recipe" for a prompt.
*   **`call_id`**: Unique identifier (e.g., `agent.system`, `hooks.generate`).
*   **`blocks`**: List of markdown file paths to assemble.
*   **`required_vars`**: Variables that *must* be provided at runtime.
*   **`defaults`**: Default values for variables.

### `PromptRegistry`
A central method in `app/prompt_compiler.py` registers all available `PromptSpec`s. This acts as the catalog of all AI interactions.

### `PromptBuilder`
The engine that executes the recipe:
1.  **Validation**: Checks missing required variables.
2.  **Assembly**: Reads `.md` files from `prompts/`.
3.  **Rendering**: Interpolates variables (`{{variable}}`).
4.  **Integration**: Used internally by the `run_llm` gateway to prepare inputs.
5.  **Logging**: The `run_llm` gateway writes the final string to `data/llm_gateway.log` for inspection.

## 2. Directory Structure (`prompts/`)

*   **`default/`**: Core system prompts (e.g., `main.role.md`, `main.solving.md`).
*   **`shared/`**: Reusable components (e.g., `memory_user.md`, `output_format.md`).
*   **`components/`**: Specific feature blocks.

## 3. How to Add a New Prompt

1.  **Create File**: Add `prompts/my_feature/my_task.md`.
2.  **Register Spec**: In `app/prompt_compiler.py`:
    ```python
    self.register(PromptSpec(
        call_id="my_feature.task",
        blocks=["my_feature/my_task.md"],
        required_vars=["user_input"]
    ))
    ```
3.  **Call It**:
    ```python
    from app.llm_controller import run_llm
    resp_msg, meta = await run_llm("my_feature.task", {"user_input": "hello"})
    content = resp_msg.content
    ```

## 4. Privacy & Logs
*   **Redaction**: If `PRIVACY_MODE` is enabled, prompt logs are redacted.
*   **Hash**: Every compiled prompt generates a hash for tracking changes.
