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

---

## 2. Test Suite Organization

The `tests/` directory is organized by feature area:

| File | Focus Area | Key Checks |
|------|------------|------------|
| `test_workflow.py` | **Core Logic** | Verifies the "Traffic Light" State Machine (Collecting -> Execute). Ensures routers behave deterministically. |
| `test_memory_gates.py` | **Memory** | Checks the `MemoryRater`'s allowlists and blocklists. Ensures "Option A" isn't saved as a fact. |
| `test_security_critical.py` | **Security** | Verifies `safe_join` blocks path traversal (`../../`). Checks `ScopeGuardian` rejections. |
| `test_integration_graph.py` | **Integration** | Runs a simulated end-to-end conversation through the LangGraph nodes. |
| `test_search_providers.py` | **Tools** | Mock-tests the Tavily/SerpAPI switch logic. |
| `test_llm_system.py` | **Model Ops** | Verifies the Tiered LLM selector (`select_model`) picks the right tier. |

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
*   The `test_memory_gates.py` and `test_workflow.py` are **Critical Path**. If these fail, the agent is broken.
