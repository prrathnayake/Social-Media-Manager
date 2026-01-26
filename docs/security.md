# Security & Hardening

This agent is built with enterprise-grade security practices to prevent common AI risks like prompt injection, data leakage, and system compromise.

## 1. Policy Guards (`app/policy/`)

### Input Sanitization (`PolicyGuard.sanitize`)
Before any user input reaches the LLM, it is scanned for sensitive patterns:
*   **API Keys**: `sk-proj...`, AWS keys.
*   **PII**: Emails, Phone numbers (configurable).
*   **Action**: These are replaced with `<REDACTED:API_KEY>` in the prompt.

### Output Filtering (`PolicyGuard.filter_output`)
Before the LLM's response is shown to the user, it is re-scanned:
*   **Leakage**: Prevents the agent from accidentally echoing back keys or system instructions.
*   **Jailbreaks**: Detects attempts to dump the system prompt.

## 2. Path Confinement (`safe_join`)
**File**: `app/security.py`

When the agent uses file system tools (ingesting files, saving images), we strictly enforce path confinement:
*   **Root**: All operations are jailed to `data/projects/<project_id>/`.
*   **Logic**:
    *   Rejects absolute paths (e.g., `/etc/passwd`).
    *   Rejects traversal sequence (`../../`).
    *   Resolves canonical paths to ensure they stay within the jail.

## 3. Scope Guardian (`app/scope.py`)
To keep the agent focused and efficient, a dedicated T0 (lightweight) LLM call classifies every request at the start:
*   **In-Scope**: Social media, content creation, scheduling, marketing.
*   **Out-of-Scope**: Writing Python code (unrelated), General Chat, Math.
*   **Result**: Out-of-scope queries are rejected immediately with a polite refusal, saving tokens on the main chain.

## 4. Usage Limits (`UsageGuard`)
**File**: `app/usage.py`

*   **Quotas**: Users have daily/monthly limits on "Work Units".
*   **Cost Awareness**: Different actions cost different amounts (e.g., Research = 5 units, Search = 1 unit).
*   **Hard Limits**: The system throws a `QuotaExceededError` if limits are hit.

## 5. Tool Gateway (Defense-in-Depth)
**Files**: `app/llm_controller.py` (Layer 1), `app/graph.py` (Layer 2)

We implement strictly gated tool access to prevent the LLM from executing unauthorized actions:
*   **Layer 1 (Gateway)**: Filters tools *before* they are bound to the LLM. 
    *   **Prefix Block**: Utility calls (e.g., `controller.`, `intent.`) are barred from all tools.
    *   **Mode Gate**: Unsafe tools (e.g., `generate_media`, `schedule_post`) are only enabled in `EXECUTE` mode.
    *   **Spec Gate**: Tools are disabled if mandatory brief fields (e.g., `brand_name`) are missing.
*   **Layer 2 (Execution)**: Validates every tool call *at the runtime junction*.
    *   **Policy Check**: Re-verifies tool against the domain allowlist.
    *   **Schema Check**: Rejects tool calls with unknown arguments (detects prompt injection).

## 6. Brief Safety (Data Integrity)
**File**: `app/specs.py`

To prevent "Prompt Stuffing" and injection via structured data:
*   **Nesting Limit**: Recursively rejects patches with a nesting depth > 2.
*   **Length Limit**: Enforces a 300-character cap on individual string values.
