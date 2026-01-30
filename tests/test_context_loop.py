import pytest
from unittest.mock import MagicMock, AsyncMock
from app.nodes.context import ContextVerifier, ContextReporter

@pytest.fixture
def mock_llm_setup():
    llms = MagicMock()
    # Setup async ainvoke mock if needed, but run_llm uses llms object differently.
    # BaseProcessor uses self.llms.
    # We need to assume run_llm is mocked or we mock the processor's llm handling?
    # Actually, BaseProcessor calls `app.llm_controller.run_llm`.
    # We should mock `app.nodes.context.run_llm` to avoid external calls.
    return llms

@pytest.mark.asyncio
async def test_verify_context_ready(mocker):
    # Mock run_llm
    mock_run = mocker.patch("app.nodes.context.run_llm", new_callable=AsyncMock)
    mock_msg = MagicMock()
    mock_msg.content = '{"status": "READY", "missing_info": [], "tool_calls": []}'
    mock_run.return_value = (mock_msg, {})
    
    verifier = ContextVerifier(MagicMock())
    result = await verifier.run("input", {})
    
    assert result["status"] == "READY"
    assert result["tool_calls"] == []

@pytest.mark.asyncio
async def test_verify_context_incomplete(mocker):
    mock_run = mocker.patch("app.nodes.context.run_llm", new_callable=AsyncMock)
    mock_msg = MagicMock()
    mock_msg.content = '{"status": "INCOMPLETE", "tool_calls": [{"tool": "search", "query": "cats"}]}'
    mock_run.return_value = (mock_msg, {})
    
    verifier = ContextVerifier(MagicMock())
    result = await verifier.run("input", {})
    
    assert result["status"] == "INCOMPLETE"
    assert len(result["tool_calls"]) == 1
    assert result["tool_calls"][0]["query"] == "cats"

@pytest.mark.asyncio
async def test_context_reporter(mocker):
    mock_run = mocker.patch("app.nodes.context.run_llm", new_callable=AsyncMock)
    mock_msg = MagicMock()
    mock_msg.content = "## Context Report\nEverything is good."
    mock_run.return_value = (mock_msg, {})
    
    reporter = ContextReporter(MagicMock())
    report = await reporter.run("input", {}, "")
    
    assert "Context Report" in report
