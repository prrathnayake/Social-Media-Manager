from __future__ import annotations
from typing import Dict, Any, List
from app.processors import BaseProcessor
from app.llm_controller import run_llm
from app.logger import get_logger
from app.structured_logger import log_step # NEW

logger = get_logger()

class TaskClassifier(BaseProcessor):
    """Decide domain/task type from report."""
    async def run(self, context_report: str) -> Dict[str, Any]:
        log_step("planning", "🧠 Classifying Task Domain...")
        resp, _ = await run_llm(
            call_id="planning_loop.classify",
            variables={"context_report": context_report},
            llms=self.llms
        )
        result = self._parse_json(resp.content)
        log_step("planning", f"🏷️ Domain: {result.get('domain', 'UNKNOWN')} | Job: {result.get('job_type', 'UNKNOWN')}")
        return result

class PlanDrafter(BaseProcessor):
    """Create initial plan."""
    async def run(self, context_report: str, domain: str, job_type: str) -> Dict[str, Any]:
        log_step("planning", f"✍️ Drafting Plan for {domain}...")
        resp, _ = await run_llm(
            call_id="planning_loop.draft",
            variables={
                "context_report": context_report,
                "domain": domain,
                "job_type": job_type
            },
            llms=self.llms
        )
        payload = self._parse_json(resp.content)
        # Ensure it has a steps list
        if "steps" not in payload: payload["steps"] = []
        log_step("planning", f"📋 Draft created with {len(payload['steps'])} steps.")
        return payload

class PlanCritic(BaseProcessor):
    """Review plan, optionally requesting revision."""
    async def run(self, current_plan: Dict, context_report: str, internal_feedback: List[str]) -> Dict[str, Any]:
        import json
        log_step("planning", "🤔 Critic reviewing plan...")
        resp, _ = await run_llm(
            call_id="planning_loop.critic",
            variables={
                "current_plan": json.dumps(current_plan, indent=2),
                "context_report": context_report,
                "internal_feedback": "\n".join(internal_feedback) if internal_feedback else "None"
            },
            llms=self.llms
        )
        result = self._parse_json(resp.content)
        
        status = result.get('status', 'APPROVED')
        if status != 'APPROVED':
            log_step("planning", f"🔙 Critic request revision: {result.get('feedback')}")
        else:
            log_step("planning", "✅ Plan Approved by Critic.")
             
        return result

class PlanFinalizer(BaseProcessor):
    """Format final instructions for generation."""
    async def run(self, current_plan: Dict, context_report: str) -> str:
        import json
        log_step("planning", "🏁 Finalizing execution instructions...")
        resp, _ = await run_llm(
            call_id="planning_loop.finalize",
            variables={
                "current_plan": json.dumps(current_plan, indent=2),
                "context_report": context_report
            },
            llms=self.llms
        )
        payload = self._parse_json(resp.content)
        if isinstance(payload, dict) and payload.get("final_prompt"):
            return payload.get("final_prompt", "")
        return resp.content
