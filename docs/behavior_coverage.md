# Agent Behavior Coverage Map

> Maps each required behavior to code location, state fields, and test.

## Pipeline Behaviors

| # | Behavior | File:Function | State Fields | Test |
|---|----------|---------------|--------------|------|
| 1 | **Scope Lock** | `app/scope.py:ScopeGuardian.check()` | N/A | `test_scope_guard.py` |
| 2 | **Intent Clarifier** | `app/graph.py:control_decision_node` + `app/processors.py:IntentClarifier` | `confidence`, `detected_intent` | `test_controller.py` |
| 3 | **Context Assembly** | `app/context.py:ContextAssembler` | N/A | `test_context_assembly.py` |
| 4 | **Memory Retrieval** | `memory/core.py:MemoryStore.search()` | `facts_user` | `test_memory_management.py` |
| 5 | **Hybrid Confidence** | `app/graph.py:control_decision_node` | `confidence` | `test_confidence_control.py` |
| 6 | **One-Clarification Rule** | `app/graph.py:router` (line 149-154) | `clarification_attempts`, `intent_id` | `test_intent_refinement.py` |
| 7 | **Intent Latch** | `app/graph.py:control_decision_node` | `intent_confirmed`, `execution_mode`, `skip_nodes` | `test_e2e_node_order.py` |
| 8 | **Asset Log** | `memory/core.py:AssetLog` | N/A | `test_asset_log.py` |
| 9 | **Memory Archive** | `memory/core.py:MemoryStore.archive_memory()` | `is_active` | `test_memory_archival.py` |
| 10 | **Tool Fatal Error** | `app/graph.py:run_tools_node` (line 948-958) | `tool_fatal_error` | `test_tool_reliability.py` |

## LLM Call Inventory

| call_id | File:Function | Policy | Memory? | RAG? | Validated? |
|---------|---------------|--------|---------|------|------------|
| `guard.scope` | `app/scope.py:check` | minimal | ❌ | ❌ | ✅ |
| `controller` | `app/graph.py:control_decision_node` | standard_chat | ❌ | ❌ | ✅ |
| `intent.clarify` | `app/graph.py:control_decision_node` | minimal | ❌ | ❌ | ✅ |
| `pipeline.research_gate` | `app/processors.py:ResearchGate` | Partial | ❌ | ❌ | ✅ |
| `pipeline.inspiration_gate` | `app/processors.py:InspirationGate` | Partial | ❌ | ❌ | ✅ |
| `pipeline.synthesize` | `app/processors.py:FactSynthesizer` | None | ❌ | ❌ | ✅ |
| `memory.extract` | `app/processors.py:MemoryRater` | None | ❌ | ✅ | ✅ |
| `hooks.generate` | `app/graph.py:build_prompt_node` | None | ✅ | ✅ | ✅ |

## State Fields (graph.py)

| Field | Type | Reset On | Purpose |
|-------|------|----------|---------|
| `intent_id` | str | new intent | Hash of current intent |
| `intent_confirmed` | bool | new intent | Latch flag |
| `clarification_attempts` | int | intent change | Counter per intent |
| `confidence` | float | each turn | Hybrid score 0.0-1.0 |
| `execution_mode` | str | new chat | COLLECTING/PROPOSE/EXECUTE |
| `delegated` | bool | new intent | User delegated decision |
| `skip_nodes` | list | each turn | Gates to skip |
| `detected_intent` | str | new intent | Current intent enum |
| `tool_fatal_error` | bool | each turn | Non-retryable error flag |

## Approval Signal Detection

| Location | Tokens Detected |
|----------|-----------------|
| `app/guards.py:is_approval()` | "yes", "go ahead", "generate now", "start generating", etc. |
| `app/guards.py:is_delegation()` | "you decide", "your choice", "do what's best", etc. |

## Asset Reuse Gate

| Query | Filter | Location |
|-------|--------|----------|
| `find_reusable_asset()` | `status = 'approved'` | `memory/core.py:AssetLog` |
| Pattern extraction | `status = 'approved'` | `app/processors.py:PatternExtractor` |

## Memory Validation Gates

| Gate | Rule | Location |
|------|------|----------|
| Key allowlist | Only ALLOWED_KEYS stored | `app/processors.py:MemoryRater._validate_candidate` |
| Confidence | >= 0.75 | `app/processors.py:MemoryRater._validate_candidate` |
| Source quote | Must exist in user text | `app/processors.py:MemoryRater._validate_candidate` |
| Assumption block | Reject patterns like "I assumed" | `app/guards.py:is_assumption()` |

## Required Tests (Proof Set)

| Test | Status | File |
|------|--------|------|
| One clarification per intent | ✅ | `test_intent_refinement.py` |
| Intent latch forces execute | ✅ | `test_e2e_node_order.py` |
| Asset reuse gate | ✅ | `test_asset_log.py` |
| Memory archive on conflict | ✅ | `test_memory_archival.py` |
| Fatal tool error stops retry | ✅ | `test_tool_reliability.py` |
| Context filtering per policy | ✅ | `test_trace_audit.py` |
| Policy coverage (specs) | ✅ | `test_policy_coverage.py` |
