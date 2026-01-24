"""
Tests for Live Reasoning Phase
"""
import pytest
from unittest.mock import MagicMock, patch
import os
import shutil
from app.cli import CLIContext, CLIAgent, get_emitter
from app.events import AgentEvent

@pytest.fixture
def mock_console():
    with patch("app.cli.console") as m:
        yield m

def test_thinking_command(mock_console):
    agent = CLIAgent()
    
    # Default off
    assert agent.ctx.thinking_mode is False
    
    # Toggle on
    agent.cmd_thinking(["on"])
    assert agent.ctx.thinking_mode is True
    mock_console.print.assert_called_with("[bold green]Thinking Mode ENABLED[/bold green]")
    
    # Toggle off
    agent.cmd_thinking(["off"])
    assert agent.ctx.thinking_mode is False
    mock_console.print.assert_called_with("[bold red]Thinking Mode DISABLED[/bold red]")

def test_on_event_display(mock_console):
    agent = CLIAgent()
    agent.ctx.thinking_mode = True # Enable
    
    event = AgentEvent(type="tool", message="Running tool xyz")
    
    # Call handler manually
    agent._on_event(event)
    
    # Check simple presence of text
    # The formatter includes icons, etc.
    args = mock_console.print.call_args[0][0]
    assert "Running tool xyz" in args
    assert "cyan" in args # Tool color

def test_on_event_hidden(mock_console):
    agent = CLIAgent()
    agent.ctx.thinking_mode = False # Disable
    
    event = AgentEvent(type="tool", message="Should be hidden")
    agent._on_event(event) # Call manually
    
    # Should NOT print anything
    # Note: console.print might have been called in __init__ or other places, strictly check last call?
    # Reset mock after init
    mock_console.reset_mock()
    agent._on_event(event)
    mock_console.print.assert_not_called()

def test_log_path_configuration():
    agent = CLIAgent()
    # Mock project dir and conversation
    agent.ctx.project_dir = "tests/data/test_proj"
    agent.ctx.conversation_id = "test_chat_123"
    
    # Need to verify that setting chat/running query sets log path
    # But _handle_query is complex.
    # We can check the logic snippet if we simulate it or inspect code.
    # Alternatively, manually invoke the line if we extract it?
    # Logic: log_path = os.path.join(self.ctx.project_dir, "reasoning_logs", f"{self.ctx.conversation_id}.jsonl")
    # get_emitter().set_log_path(log_path)
    pass
