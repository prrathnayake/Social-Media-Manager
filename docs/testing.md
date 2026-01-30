# 🧪 Testing Strategy

The Social Media Agent is backed by a comprehensive test suite using `pytest`. This document explains how to run, understand, and extend the tests.

## 1. Running Tests

### The Basics
Run the full suite:
```bash
pytest tests/
```

Run with verbose output (shows individual test names):
```bash
pytest -v tests/
```

### Targeted Testing
Run only the workflow logic tests (fast):
```bash
pytest tests/test_workflow.py
```

Run security compliance tests:
```bash
pytest tests/test_security_critical.py
```

### Live E2E Scenarios
These run real (or mocked) multi-turn conversations through the graph using YAML definitions.
```bash
# Run a specific scenario (mock mode)
python tests/live/runner.py --scenario simple_approval --mock

# Run a live smoke suite
python tests/live/runner.py --suite smoke
```

---

## 2. Test Suite Organization

The `tests/` directory is organized by feature area:

| File | Focus Area | Key Checks |
|------|------------|------------|
| `test_workflow.py` | **Core Logic** | Verifies state machine transitions and triggers. |
| `test_context_loop.py` | **Context Loop** | Unit tests for `ContextVerifier`, `ExecuteTools`, and `ContextReporter`. |
| `test_planning_loop.py` | **Planning Loop** | Unit tests for `PlanDrafter`, `PlanCritic`, and `PlanFinalizer`. |
| `test_integration_graph.py` | **Integration** | **CRITICAL**. Simulates end-to-end Deep Thinking flow (Context -> Plan -> Execute) through the actual Graph nodes. |
| `test_controller_retry.py`  | **Controller** | Verifies retry mechanisms for malformed LLM responses. |
| `test_memory_gates.py` | **Memory** | Checks the `MemoryRater`'s allowlists and blocklists, including the strict `confidence >= 1.0` threshold. |
| `test_tool_security.py` | **Security** | Verifies Layer 2 tool security, ensuring tools are blocked in restricted domains or modes. |
| `test_security_critical.py` | **Security** | Verifies `safe_join` blocks path traversal (`../../`). Checks `ScopeGuardian` rejections. |
| `test_search_providers.py` | **Tools** | Mock-tests the Tavily/SerpAPI switch logic. |
| `test_llm_system.py` | **Model Ops** | Verifies the Tiered LLM selector (`select_model`) picks the right tier. |
| `tests/live/` | **Live E2E** | Runs multi-turn logic scenarios (YAML based) to catch complex regression in conversational flow. |

## 3. Writing New Tests

### Unit Tests (Recommended)
We prefer **Unit Tests** that mock the LLM. This makes tests fast and free (no API costs).

**Example Pattern**:
```python
from unittest.mock import MagicMock
from app.processors import MemoryRater

def test_my_feature():
    # 1. Mock dependencies
    mock_llm = MagicMock()
    rater = MemoryRater(mock_llm)
    
    # 2. Define input
    user_input = "I like red."
    
    # 3. Call method
    result = rater.process(user_input)
    
    # 4. Assert
    assert result == "valid"
```

### Integration Tests
For tests that require the full Graph (`test_integration_graph.py`), we use `langgraph`'s state simulation. These tests often mock the *Network* (API calls) but run the real *Graph Logic*.

## 4. Continuous Integration (CI)
*   Tests should be run before every commit.
*   The `test_integration_graph.py`, `test_memory_gates.py`, and `test_workflow.py` are **Critical Path**. If these fail, the agent is broken.
