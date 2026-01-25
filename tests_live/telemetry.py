"""
Telemetry System for Live E2E Tests

Records structured events during scenario execution.
Enables diffing runs and catching regressions.
"""
import os
import json
from datetime import datetime
from typing import Any, Dict, Optional
from dataclasses import dataclass, asdict
from enum import Enum


class EventType(Enum):
    SCENARIO_START = "scenario_start"
    SCENARIO_END = "scenario_end"
    USER_MESSAGE = "user_message"
    INTENT_RESOLVED = "intent_resolved"
    LLM_CALL_STARTED = "llm_call_started"
    LLM_CALL_FINISHED = "llm_call_finished"
    TOOL_CALL_STARTED = "tool_call_started"
    TOOL_CALL_FINISHED = "tool_call_finished"
    ASSET_LOGGED = "asset_logged"
    MEMORY_WRITTEN = "memory_written"
    MEMORY_ARCHIVED = "memory_archived"
    ASSUMPTION_MADE = "assumption_made"
    CLARIFICATION_ASKED = "clarification_asked"
    APPROVAL_DETECTED = "approval_detected"
    ERROR = "error"


@dataclass
class TelemetryEvent:
    event_type: str
    timestamp: str
    scenario_id: str
    step_index: int
    data: Dict[str, Any]
    duration_ms: Optional[float] = None


class TelemetryRecorder:
    """Records telemetry events to JSONL file."""
    
    def __init__(self, scenario_id: str, run_id: str):
        self.scenario_id = scenario_id
        self.run_id = run_id
        self.step_index = 0
        self.events = []
        
        # Create log directory
        self.log_dir = f"tests_live/logs/{scenario_id}/{run_id}"
        os.makedirs(self.log_dir, exist_ok=True)
        self.log_path = os.path.join(self.log_dir, "trace.jsonl")
        
        # Metrics
        self.metrics = {
            "llm_calls": 0,
            "tool_calls": 0,
            "clarifications": 0,
            "assumptions": 0,
            "errors": 0,
            "tokens_in": 0,
            "tokens_out": 0
        }
    
    def record(self, event_type: EventType, data: Dict[str, Any] = None, 
               duration_ms: float = None):
        """Record a telemetry event."""
        event = TelemetryEvent(
            event_type=event_type.value,
            timestamp=datetime.now().isoformat(),
            scenario_id=self.scenario_id,
            step_index=self.step_index,
            data=data or {},
            duration_ms=duration_ms
        )
        
        self.events.append(event)
        
        # Write to JSONL immediately
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(event)) + "\n")
        
        # Update metrics
        self._update_metrics(event_type, data)
    
    def _update_metrics(self, event_type: EventType, data: Dict):
        if event_type == EventType.LLM_CALL_FINISHED:
            self.metrics["llm_calls"] += 1
            self.metrics["tokens_in"] += data.get("tokens_in", 0)
            self.metrics["tokens_out"] += data.get("tokens_out", 0)
        elif event_type == EventType.TOOL_CALL_FINISHED:
            self.metrics["tool_calls"] += 1
        elif event_type == EventType.CLARIFICATION_ASKED:
            self.metrics["clarifications"] += 1
        elif event_type == EventType.ASSUMPTION_MADE:
            self.metrics["assumptions"] += 1
        elif event_type == EventType.ERROR:
            self.metrics["errors"] += 1
    
    def next_step(self):
        """Increment step index."""
        self.step_index += 1
    
    def get_summary(self) -> Dict:
        """Return metrics summary."""
        return {
            "scenario_id": self.scenario_id,
            "run_id": self.run_id,
            "total_events": len(self.events),
            **self.metrics
        }
