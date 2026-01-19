"""
Agent Activity Stream - Event Emitter System.
Provides visibility into agent reasoning and actions.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, List, Optional
import json
import os

from app.logger import get_logger

logger = get_logger()


@dataclass
class AgentEvent:
    """Represents an agent activity event."""
    type: str        # retrieve | respond | tool | persist | memory
    message: str     # human-readable status
    ts: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> dict:
        return {
            "ts": self.ts.isoformat(),
            "type": self.type,
            "message": self.message
        }


# Event type icons for CLI display
EVENT_ICONS = {
    "retrieve": "🔍",
    "respond": "🧠",
    "tool": "🛠",
    "persist": "💾",
    "memory": "📝",
    "done": "✅",
    "error": "❌",
}


class EventEmitter:
    """
    Simple event emitter for agent activity stream.
    Supports multiple subscribers and per-thread logging.
    """
    
    def __init__(self):
        self._subscribers: List[Callable[[AgentEvent], None]] = []
        self._log_path: Optional[str] = None
        self._enabled: bool = True
    
    def subscribe(self, callback: Callable[[AgentEvent], None]) -> None:
        """Add a subscriber to receive events."""
        self._subscribers.append(callback)
    
    def unsubscribe(self, callback: Callable[[AgentEvent], None]) -> None:
        """Remove a subscriber."""
        if callback in self._subscribers:
            self._subscribers.remove(callback)
    
    def set_log_path(self, path: str) -> None:
        """Set the path for persisting events (tasks.jsonl)."""
        self._log_path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
    
    def set_enabled(self, enabled: bool) -> None:
        """Enable/disable event emission."""
        self._enabled = enabled
    
    def emit(self, event_type: str, message: str) -> None:
        """
        Emit an event to all subscribers.
        
        Args:
            event_type: Type of event (retrieve, respond, tool, persist, memory, done)
            message: Human-readable description
        """
        if not self._enabled:
            return
            
        event = AgentEvent(type=event_type, message=message)
        
        # Notify subscribers
        for subscriber in self._subscribers:
            try:
                subscriber(event)
            except Exception as e:
                logger.warning(f"Event subscriber error: {e}")
        
        # Persist to log file
        if self._log_path:
            try:
                with open(self._log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(event.to_dict()) + "\n")
            except Exception as e:
                logger.warning(f"Failed to persist event: {e}")


# Global emitter instance
_emitter: Optional[EventEmitter] = None


def get_emitter() -> EventEmitter:
    """Get or create the global event emitter."""
    global _emitter
    if _emitter is None:
        _emitter = EventEmitter()
    return _emitter


def emit(event_type: str, message: str) -> None:
    """Convenience function to emit an event."""
    get_emitter().emit(event_type, message)


def format_event_cli(event: AgentEvent) -> str:
    """Format an event for CLI display."""
    icon = EVENT_ICONS.get(event.type, "•")
    return f"[Agent] {icon} {event.message}"
