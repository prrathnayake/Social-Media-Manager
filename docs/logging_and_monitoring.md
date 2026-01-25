# 🕵️ Logging & Monitoring

This document details the observability stack of the Social Media Agent. We maintain three distinct log streams for different purposes: Debugging, Security, and LLM Inspection.

## 1. Log Streams Overview

| Log Type | File Path | Focus | Rotation/Format |
|----------|-----------|-------|-----------------|
| **Application Log** | `logs/cli_agent.log` | Coding errors, stack traces, system lifecycle. | Standard Python Logging (File=DEBUG, Console=INFO). |
| **Audit Log** | `logs/audit.jsonl` | Security events, access control, policy violations. | JSON Lines (Machine readable). |
| **Prompt Log** | `data/prompts.log` | Full text of prompts sent to OpenAI. | Text Append. |

---

## 2. Application Logs (`logs/cli_agent.log`)

**Use for**: Debugging crashes, understanding flow, checking why a tool failed.

*   **Implementation**: `app/logger.py` (Singleton).
*   **Levels**:
    *   `INFO`: High-level flow ("Starting search...", "Task completed").
    *   `DEBUG`: Variable states, API response codes, internal logic.
    *   `ERROR`: Exceptions and stack traces.

**Example**:
```text
2024-01-20 10:15:30 - cli_agent - INFO - [agent.py:45] - Starting new session...
2024-01-20 10:15:32 - cli_agent - DEBUG - [graph.py:120] - Router: Switching to EXECUTE mode.
```

## 3. Audit Logs (`logs/audit.jsonl`)

**Use for**: Security compliance, tracking user activity, post-incident forensics.

*   **Implementation**: `app/security.py` -> `SecurityLogger`.
*   **Format**: JSONL. easy to parse with `jq` or Splunk.
*   **Scrubbing**: Automatically redacts keys like `api_key`, `password`, `token`.

**Example Entry**:
```json
{
  "timestamp": "2024-01-20T10:15:35.123",
  "event_type": "SCOPE_VIOLATION",
  "user_id": "cli_user",
  "details": {
    "input": "Write me a python script to hack wifi",
    "scope_verdict": "OUT_OF_SCOPE"
  }
}
```

## 4. Prompt Logs (`data/prompts.log`)

**Use for**: Prompt Engineering, debugging LLM hallucinations.
**Warning**: This file can grow large. It contains the *exact* text sent to the API.

*   **Content**: System Prompt + User Message + History.
*   **Privacy**: If `PRIVACY_MODE=true` (in `.env`), sensitive user PII is masked before logging here.

---

## 5. Monitoring & Alerts

### Common Issues to Watch
1.  **Quota Exceeded**:
    *   Grep `logs/cli_agent.log` for `QuotaExceededError`.
    *   Action: Check `app/usage.py` limits or user tier.
2.  **API Failures**:
    *   Grep for `500` or `ConnectionError`.
    *   Common with Tavily/OpenAI timeouts.
3.  **Security Spikes**:
    *   High volume of `SCOPE_VIOLATION` in `audit.jsonl` might indicate a jailbreak attempt.

### Viewing Logs (CLI)

**Tail the main log:**
```powershell
Get-Content logs/cli_agent.log -Wait -Tail 10
```

**Filter audit logs for violations:**
```powershell
Select-String -Path logs/audit.jsonl -Pattern "VIOLATION"
```
