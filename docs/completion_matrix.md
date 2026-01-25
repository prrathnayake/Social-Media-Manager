# SMA Project Completion Matrix

> **Purpose**: Track feature status, code locations, and verification evidence.

## System Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  CLI Entry  │ ──▶ │   Graph     │ ──▶ │  LLM Calls  │
│  app/cli.py │     │ app/graph.py│     │ Processors  │
└─────────────┘     └─────────────┘     └─────────────┘
                           │
        ┌──────────────────┼──────────────────┐
        ▼                  ▼                  ▼
  ┌───────────┐     ┌───────────┐     ┌───────────┐
  │  Memory   │     │   RAG     │     │  Assets   │
  │memory/core│     │ app/rag   │     │app/assets │
  └───────────┘     └───────────┘     └───────────┘
```

## Feature Status

| Feature | Module | Status | Tests |
|:--------|:-------|:------:|:------|
| Context Firewall | `app/context.py` | ✅ | `test_context_assembly.py` |
| Hybrid Confidence | `app/processors.py` | ✅ | `test_confidence_control.py` |
| Asset Log | `memory/core.py` | ✅ | `test_asset_log.py` |
| Memory Archival | `memory/core.py` | ✅ | `test_memory_archival.py` |
| Graph Watchdog | `app/guards.py` | ✅ | `test_policy_coverage.py` |
| Approval Signals | `app/guards.py` | ✅ | `test_policy_coverage.py` |
| Memory Guards | `app/guards.py` | ✅ | `test_policy_coverage.py` |
| Structured Logging | `app/prompt_compiler.py` | ✅ | N/A |

## Key Files

| File | Purpose |
|:-----|:--------|
| `app/guards.py` | Watchdog, approval detection, memory validation |
| `app/context.py` | ContextPolicy, ContextAssembler |
| `app/prompt_compiler.py` | PromptBuilder, PromptSpec, Registry |
| `app/processors.py` | ControlDecision, Research/Inspiration Gates |
| `memory/core.py` | MemoryStore, OrganicMemory, AssetLog |

## Environment Variables

| Variable | Default | Purpose |
|:---------|:--------|:--------|
| `DEBUG_PROMPTS` | `0` | Set to `1` to log raw prompt content |
| `SMA_USER` | `local_user` | Override user ID |

## Running Tests

```bash
pytest tests/test_confidence_control.py tests/test_asset_log.py tests/test_memory_archival.py tests/test_context_assembly.py tests/test_trace_audit.py tests/test_policy_coverage.py
```

## Commits

| Hash | Description |
|:-----|:------------|
| `46e2dfd` | Autonomous Employee Upgrade |
| `22f1d14` | Context Firewall |
| `b60b781` | Code Review & Matrix |
| `0c19cf9` | Production Hardening |
