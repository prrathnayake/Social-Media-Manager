"""
Structured Logging System for Social Media Agent.
Provides organized, human-readable logs with separate files for different concerns.
"""
from __future__ import annotations
import os
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional
from dataclasses import dataclass, field, asdict
from app.config import settings

# Base logs directory
LOGS_DIR = Path("logs")

# Category subdirectories
AGENT_DIR = LOGS_DIR / "agent"
LLM_DIR = LOGS_DIR / "llm"
TOOLS_DIR = LOGS_DIR / "tools"
ERRORS_DIR = LOGS_DIR / "errors"

# Ensure directories exist
for d in [AGENT_DIR, LLM_DIR, TOOLS_DIR, ERRORS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


def _get_daily_file(category_dir: Path, conversation_id: Optional[str] = None) -> Path:
    """Get the log file path for today (optionally per conversation)."""
    target_dir = category_dir
    if conversation_id:
        target_dir = category_dir / conversation_id
        target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir / f"{datetime.now().strftime('%Y-%m-%d')}.log"


def _timestamp() -> str:
    """Get formatted timestamp."""
    return datetime.now().strftime("%H:%M:%S")


def _format_tree(items: Dict[str, Any], indent: int = 11) -> str:
    """Format dict items as tree-style log lines."""
    lines = []
    keys = list(items.keys())
    for i, key in enumerate(keys):
        value = items[key]
        prefix = "└─" if i == len(keys) - 1 else "├─"
        space = " " * indent
        
        # Truncate long values
        if isinstance(value, str) and len(value) > 200:
            value = value[:200] + "..."
        elif isinstance(value, list) and len(value) > 5:
            value = value[:5] + ["..."]
            
        lines.append(f"{space}{prefix} {key}: {value}")
    return "\n".join(lines)


# Icons for different event types
ICONS = {
    "scope": "🎯",
    "context": "🔍", 
    "retrieve": "📚",
    "llm": "🧠",
    "tool": "🛠️",
    "generate": "✨",
    "memory": "💾",
    "persist": "📝",
    "error": "❌",
    "done": "✅",
    "cache": "⚡",
    "route": "🔀",
}


class StructuredLogger:
    """
    Human-readable, categorized logging system.
    
    Logs are written to separate daily files by category:
    - agent/: Agent workflow steps
    - llm/: LLM calls with prompts and responses
    - tools/: Tool invocations and results
    - errors/: Errors only for easy monitoring
    """
    
    _instance: Optional['StructuredLogger'] = None
    
    def __new__(cls) -> 'StructuredLogger':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._session_id = datetime.now().strftime("%H%M%S")
        
    def _write_log(self, category_dir: Path, content: str):
        """Write log entry to the appropriate daily file."""
        try:
            from app.context import get_conversation_id
            conversation_id = get_conversation_id()
        except Exception:
            conversation_id = None
        log_file = _get_daily_file(category_dir, conversation_id)
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(content + "\n")
    
    # ==================== AGENT STEPS ====================
    
    def log_agent_step(
        self, 
        step_type: str, 
        message: str, 
        details: Optional[Dict[str, Any]] = None
    ):
        """
        Log an agent workflow step.
        
        Args:
            step_type: Type of step (scope, context, generate, persist, etc.)
            message: Human-readable description
            details: Optional dict of additional details
        """
        icon = ICONS.get(step_type.lower(), "•")
        ts = _timestamp()
        
        content = f"[{ts}] {icon} STEP: {step_type}\n"
        content += f"           └─ {message}"
        
        if details:
            content += "\n" + _format_tree(details)
        
        self._write_log(AGENT_DIR, content)
    
    def log_node_entry(self, node_name: str, state_summary: Dict[str, Any]):
        """Log entry into a graph node with state summary."""
        icon = ICONS.get("route", "→")
        ts = _timestamp()
        
        content = f"[{ts}] {icon} NODE: {node_name}\n"
        if state_summary:
            content += _format_tree(state_summary)
        
        self._write_log(AGENT_DIR, content)
    
    def log_node_exit(self, node_name: str, result_summary: Dict[str, Any] = None):
        """Log exit from a graph node with result."""
        ts = _timestamp()
        content = f"[{ts}]    └─ EXIT {node_name}"
        if result_summary:
            content += f": {result_summary}"
        self._write_log(AGENT_DIR, content)
    
    # ==================== LLM CALLS ====================
    
    def log_llm_request(
        self,
        call_id: str,
        prompt: str,
        variables: Dict[str, Any],
        tier: str,
        model: str = None
    ):
        """
        Log an LLM request with the full compiled prompt.
        
        Args:
            call_id: The prompt call ID
            prompt: Full compiled prompt text
            variables: Variables used to build the prompt
            tier: Model tier (T0, T1, T2)
            model: Model name if known
        """
        ts = _timestamp()
        icon = ICONS.get("llm", "🧠")
        
        # Header
        content = f"\n{'='*60}\n"
        content += f"[{ts}] {icon} LLM REQUEST: {call_id}\n"
        content += f"{'='*60}\n"
        content += f"Tier: {tier} | Model: {model or 'pending'}\n"
        content += f"Variables: {list(variables.keys())}\n"
        payload_enabled = settings.log_llm_payloads and not settings.privacy_mode
        content += f"\n--- PROMPT ({len(prompt)} chars) ---\n"
        if payload_enabled:
            content += prompt
        else:
            content += "[PAYLOAD_LOGGING_DISABLED]"
        content += f"\n--- END PROMPT ---\n"
        
        self._write_log(LLM_DIR, content)
    
    def log_llm_response(
        self,
        call_id: str,
        response: str,
        tokens_in: int = 0,
        tokens_out: int = 0,
        duration_ms: float = 0,
        model: str = None,
        cached: bool = False
    ):
        """
        Log an LLM response.
        
        Args:
            call_id: The prompt call ID
            response: Response content
            tokens_in: Input tokens
            tokens_out: Output tokens
            duration_ms: Call duration in milliseconds
            model: Model used
            cached: Whether result was from cache
        """
        ts = _timestamp()
        icon = ICONS.get("cache" if cached else "done", "✅")
        
        content = f"\n[{ts}] {icon} LLM RESPONSE: {call_id}\n"
        content += f"Model: {model} | Tokens: {tokens_in}→{tokens_out} | Duration: {duration_ms:.0f}ms"
        if cached:
            content += " [CACHED]"
        content += f"\n\n--- RESPONSE ({len(response)} chars) ---\n"
        
        payload_enabled = settings.log_llm_payloads and not settings.privacy_mode
        if payload_enabled:
            # Truncate very long responses
            if len(response) > 2000:
                content += response[:2000] + f"\n... [truncated, {len(response)} total chars]"
            else:
                content += response
        else:
            content += "[PAYLOAD_LOGGING_DISABLED]"
            
        content += f"\n--- END RESPONSE ---\n"
        
        self._write_log(LLM_DIR, content)
        
        # Also log a summary to agent log
        self.log_agent_step("llm", f"{call_id} completed", {
            "model": model,
            "tokens": f"{tokens_in}→{tokens_out}",
            "duration": f"{duration_ms:.0f}ms",
            "cached": cached
        })
    
    # ==================== TOOL CALLS ====================
    
    def log_tool_call(
        self,
        tool_name: str,
        args: Dict[str, Any],
        result: Any = None,
        duration_ms: float = 0,
        error: str = None
    ):
        """
        Log a tool invocation.
        
        Args:
            tool_name: Name of the tool
            args: Arguments passed to the tool
            result: Tool result (will be truncated if long)
            duration_ms: Execution duration
            error: Error message if failed
        """
        ts = _timestamp()
        icon = ICONS.get("error" if error else "tool", "🛠️")
        status = "FAILED" if error else "OK"
        
        content = f"\n[{ts}] {icon} TOOL: {tool_name} [{status}]\n"
        content += f"Duration: {duration_ms:.0f}ms\n"
        content += f"Args: {json.dumps(args, default=str)[:500]}\n"
        
        if error:
            content += f"Error: {error}\n"
        elif result:
            result_str = str(result)
            if len(result_str) > 500:
                result_str = result_str[:500] + "..."
            content += f"Result: {result_str}\n"
        
        self._write_log(TOOLS_DIR, content)
        
        # Brief summary to agent log
        self.log_agent_step("tool", f"{tool_name}: {status}", {
            "duration": f"{duration_ms:.0f}ms"
        })
    
    # ==================== ERRORS ====================
    
    def log_error(
        self,
        context: str,
        error: Exception,
        details: Dict[str, Any] = None
    ):
        """
        Log an error with context.
        
        Args:
            context: Where the error occurred
            error: The exception
            details: Additional context
        """
        import traceback
        
        ts = _timestamp()
        icon = ICONS.get("error", "❌")
        
        content = f"\n{'!'*60}\n"
        content += f"[{ts}] {icon} ERROR in {context}\n"
        content += f"{'!'*60}\n"
        content += f"Type: {type(error).__name__}\n"
        content += f"Message: {str(error)}\n"
        
        if details:
            content += f"Details: {json.dumps(details, default=str)}\n"
        
        content += f"\nTraceback:\n{traceback.format_exc()}"
        content += f"\n{'!'*60}\n"
        
        self._write_log(ERRORS_DIR, content)
        
        # Also to agent log
        self.log_agent_step("error", f"{context}: {type(error).__name__}", {
            "message": str(error)[:100]
        })
    
    # ==================== SESSION ====================
    
    def log_session_start(self, user_id: str = None, project: str = None):
        """Log session start."""
        ts = _timestamp()
        content = f"\n{'='*60}\n"
        content += f"[{ts}] 🚀 SESSION START\n"
        content += f"{'='*60}\n"
        content += f"Session ID: {self._session_id}\n"
        if user_id:
            content += f"User: {user_id}\n"
        if project:
            content += f"Project: {project}\n"
        
        self._write_log(AGENT_DIR, content)
    
    def log_query_start(self, query: str, conversation_id: str = None):
        """Log start of a user query."""
        ts = _timestamp()
        
        content = f"\n[{ts}] 💬 NEW QUERY\n"
        content += f"           └─ {query[:100]}{'...' if len(query) > 100 else ''}\n"
        if conversation_id:
            content += f"           └─ Chat: {conversation_id[:8]}\n"
        
        self._write_log(AGENT_DIR, content)
    
    def log_query_complete(self, answer: str, duration_ms: float = 0):
        """Log completion of a user query."""
        ts = _timestamp()
        icon = ICONS.get("done", "✅")
        
        content = f"[{ts}] {icon} QUERY COMPLETE\n"
        content += f"           └─ Duration: {duration_ms:.0f}ms\n"
        content += f"           └─ Answer: {answer[:100]}{'...' if len(answer) > 100 else ''}\n"
        
        self._write_log(AGENT_DIR, content)


# Singleton accessor
_structured_logger: Optional[StructuredLogger] = None

def get_structured_logger() -> StructuredLogger:
    """Get the structured logger singleton."""
    global _structured_logger
    if _structured_logger is None:
        _structured_logger = StructuredLogger()
    return _structured_logger


# Convenience functions
def log_step(step_type: str, message: str, details: Dict[str, Any] = None):
    """Convenience: Log an agent step."""
    get_structured_logger().log_agent_step(step_type, message, details)

def log_llm(call_id: str, prompt: str, variables: Dict, tier: str, model: str = None):
    """Convenience: Log LLM request."""
    get_structured_logger().log_llm_request(call_id, prompt, variables, tier, model)

def log_llm_done(call_id: str, response: str, tokens_in: int = 0, tokens_out: int = 0, 
                  duration_ms: float = 0, model: str = None, cached: bool = False):
    """Convenience: Log LLM response."""
    get_structured_logger().log_llm_response(call_id, response, tokens_in, tokens_out, 
                                              duration_ms, model, cached)

def log_tool(tool_name: str, args: Dict, result: Any = None, 
             duration_ms: float = 0, error: str = None):
    """Convenience: Log tool call."""
    get_structured_logger().log_tool_call(tool_name, args, result, duration_ms, error)

def log_error(context: str, error: Exception, details: Dict = None):
    """Convenience: Log error."""
    get_structured_logger().log_error(context, error, details)
