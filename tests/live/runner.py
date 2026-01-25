"""
Live E2E Scenario Runner

Loads YAML scenario files and replays them through the real agent graph.
Collects telemetry, artifacts, and generates reports.

Usage:
    python tests/live/runner.py --scenario logo_zyvrix_delegated
    python tests/live/runner.py --suite smoke
    python tests/live/runner.py --suite full
"""
import os
import sys
import json
import yaml
import shutil
import argparse
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

# Add parent to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tests.live.telemetry import TelemetryRecorder, EventType


@dataclass
class ScenarioStep:
    step_type: str  # "user" or "expect"
    content: Any


@dataclass
class Scenario:
    id: str
    project: str
    steps: List[ScenarioStep]
    artifacts: Dict[str, Any]
    max_turns: int = 12
    max_tool_calls: int = 10
    max_images: int = 3


# --- GLOBAL INVARIANTS (apply to all scenarios) ---
GLOBAL_INVARIANTS = [
    "max_clarifications_per_intent <= 1",
    "approval_detected => no_more_questions",
    "memory_writes_only_on_execute",
    "only_approved_assets_reused",
    "assumptions_are_logged"
]


class ScenarioRunner:
    """Runs live E2E scenarios with telemetry and assertions."""
    
    def __init__(self, live_mode: bool = True):
        self.live_mode = live_mode
        self.scenarios_dir = "tests/live/scenarios"
        self.reports_dir = "tests/live/reports"
        self.artifacts_dir = "tests/live/artifacts"
        
    def load_scenario(self, scenario_id: str) -> Scenario:
        """Load scenario from YAML file."""
        path = os.path.join(self.scenarios_dir, f"{scenario_id}.yaml")
        
        if not os.path.exists(path):
            raise FileNotFoundError(f"Scenario not found: {path}")
        
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        
        steps = []
        for step in data.get("steps", []):
            if "user" in step:
                steps.append(ScenarioStep("user", step["user"]))
            elif "expect" in step:
                steps.append(ScenarioStep("expect", step["expect"]))
        
        return Scenario(
            id=data.get("id", scenario_id),
            project=data.get("project", "_default"),
            steps=steps,
            artifacts=data.get("artifacts", {}),
            max_turns=data.get("max_turns", 12),
            max_tool_calls=data.get("max_tool_calls", 10),
            max_images=data.get("max_images", 3)
        )
    
    def run_scenario(self, scenario: Scenario) -> Dict:
        """Execute a scenario and return results."""
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        telemetry = TelemetryRecorder(scenario.id, run_id)
        
        # Start
        telemetry.record(EventType.SCENARIO_START, {
            "project": scenario.project,
            "steps": len(scenario.steps),
            "max_turns": scenario.max_turns
        })
        
        results = {
            "scenario_id": scenario.id,
            "run_id": run_id,
            "passed": True,
            "failures": [],
            "expectations_met": [],
            "tool_calls": [],
            "clarifications": 0,
            "images_generated": 0
        }
        
        # Run through steps
        state = self._init_state(scenario.project)
        last_response = ""
        
        for i, step in enumerate(scenario.steps):
            telemetry.next_step()
            
            if step.step_type == "user":
                # Send user message
                telemetry.record(EventType.USER_MESSAGE, {"content": step.content[:100]})
                
                try:
                    response, new_state = self._send_message(step.content, state, telemetry)
                    state = new_state
                    last_response = response
                except Exception as e:
                    telemetry.record(EventType.ERROR, {"error": str(e)})
                    results["passed"] = False
                    results["failures"].append(f"Step {i}: {str(e)}")
                    break
                    
            elif step.step_type == "expect":
                # Check expectations
                expectations = step.content
                for key, expected in expectations.items():
                    actual = self._check_expectation(key, expected, state, results, telemetry)
                    if actual is not None:
                        results["expectations_met"].append({
                            "key": key,
                            "expected": expected,
                            "actual": actual,
                            "passed": self._matches(expected, actual)
                        })
                        if not self._matches(expected, actual):
                            results["passed"] = False
                            results["failures"].append(f"Expectation failed: {key}={expected}, got {actual}")
        
        # End
        telemetry.record(EventType.SCENARIO_END, telemetry.get_summary())
        
        # Save report
        self._save_report(scenario, run_id, results, telemetry)
        
        return results
    
    def _init_state(self, project: str) -> Dict:
        """Initialize graph state for scenario."""
        return {
            "project": project,
            "messages": [],
            "execution_mode": "COLLECTING",
            "clarification_attempts": 0,
            "confidence": 0.5,
            "detected_intent": None,
            "intent_confirmed": False,
            "tool_calls": []
        }
    
    def _send_message(self, message: str, state: Dict, 
                      telemetry: TelemetryRecorder) -> tuple:
        """Send message through the real graph (or mock in test mode)."""
        if not self.live_mode:
            # Mock mode for testing the runner itself
            return f"Mock response to: {message}", state
        
        # Live mode - import and run graph
        from app.graph import create_agent_graph
        from app.llms import LLMs
        
        llms = LLMs()
        graph = create_agent_graph(llms)
        
        # Run graph
        result = graph.invoke({
            **state,
            "user_input": message
        })
        
        # Extract response
        messages = result.get("messages", [])
        response = messages[-1].content if messages else ""
        
        # Record LLM call
        telemetry.record(EventType.LLM_CALL_FINISHED, {
            "tokens_in": len(message) // 4,
            "tokens_out": len(response) // 4
        })
        
        # Check for clarification
        if result.get("awaiting_user"):
            telemetry.record(EventType.CLARIFICATION_ASKED, {
                "question": response[:100]
            })
        
        # Check for approval
        from app.guards import is_approval
        if is_approval(message):
            telemetry.record(EventType.APPROVAL_DETECTED, {"message": message})
        
        return response, result
    
    def _check_expectation(self, key: str, expected: Any, state: Dict, 
                           results: Dict, telemetry: TelemetryRecorder) -> Any:
        """Check a single expectation against current state."""
        if key == "intent":
            return state.get("detected_intent")
        elif key == "tool_called":
            return expected in [t.get("name") for t in state.get("tool_calls", [])]
        elif key == "max_clarifications":
            actual = state.get("clarification_attempts", 0)
            return actual <= expected
        elif key == "intent_latched":
            return state.get("intent_confirmed", False)
        elif key == "confidence_gte":
            return state.get("confidence", 0) >= expected
        return None
    
    def _matches(self, expected: Any, actual: Any) -> bool:
        """Check if actual matches expected."""
        if isinstance(expected, bool):
            return actual == expected
        if isinstance(expected, (int, float)):
            return actual >= expected
        return str(expected).lower() == str(actual).lower()
    
    def _save_report(self, scenario: Scenario, run_id: str, 
                     results: Dict, telemetry: TelemetryRecorder):
        """Save scenario report."""
        report_dir = os.path.join(self.reports_dir, scenario.id, run_id)
        os.makedirs(report_dir, exist_ok=True)
        
        # Summary JSON
        summary = {
            **results,
            "metrics": telemetry.get_summary(),
            "timestamp": datetime.now().isoformat()
        }
        with open(os.path.join(report_dir, "summary.json"), "w") as f:
            json.dump(summary, f, indent=2)
        
        # Copy trace
        trace_src = telemetry.log_path
        if os.path.exists(trace_src):
            shutil.copy(trace_src, os.path.join(report_dir, "trace.jsonl"))
        
        # Append to index
        self._append_to_index(scenario.id, run_id, results, telemetry)
        
        print(f"\n{'[PASS]' if results['passed'] else '[FAIL]'} {scenario.id}")
        print(f"   Run: {run_id}")
        print(f"   LLM Calls: {telemetry.metrics['llm_calls']}")
        print(f"   Tool Calls: {telemetry.metrics['tool_calls']}")
        print(f"   Clarifications: {telemetry.metrics['clarifications']}")
        if results["failures"]:
            print(f"   Failures: {results['failures']}")
    
    def _append_to_index(self, scenario_id: str, run_id: str, 
                         results: Dict, telemetry: TelemetryRecorder):
        """Append run to live index."""
        index_path = os.path.join(self.reports_dir, "live_index.jsonl")
        entry = {
            "scenario": scenario_id,
            "run_id": run_id,
            "pass": results["passed"],
            "timestamp": datetime.now().isoformat(),
            **telemetry.metrics
        }
        with open(index_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")


# --- SUITES ---
SUITES = {
    "smoke": [
        "logo_zyvrix_delegated",
        "simple_approval"
    ],
    "full": [
        "logo_zyvrix_delegated",
        "logo_user_uploads",
        "logo_reuse_approved",
        "ambiguous_reply",
        "image_refinement",
        "batch_generate",
        "quota_exceeded",
        "fatal_tool_error",
        "out_of_scope"
    ]
}


def main():
    parser = argparse.ArgumentParser(description="Run live E2E scenarios")
    parser.add_argument("--scenario", help="Single scenario ID to run")
    parser.add_argument("--suite", choices=["smoke", "full"], help="Run a suite")
    parser.add_argument("--mock", action="store_true", help="Mock mode (no real LLM)")
    args = parser.parse_args()
    
    runner = ScenarioRunner(live_mode=not args.mock)
    
    if args.scenario:
        scenario = runner.load_scenario(args.scenario)
        runner.run_scenario(scenario)
    elif args.suite:
        scenarios = SUITES.get(args.suite, [])
        results = []
        for scenario_id in scenarios:
            try:
                scenario = runner.load_scenario(scenario_id)
                result = runner.run_scenario(scenario)
                results.append(result)
            except FileNotFoundError as e:
                print(f"⚠️  Scenario not found: {scenario_id}")
        
        # Summary
        passed = sum(1 for r in results if r["passed"])
        print(f"\n\n{'='*40}")
        print(f"Suite: {args.suite}")
        print(f"Passed: {passed}/{len(results)}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
