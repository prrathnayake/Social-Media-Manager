from __future__ import annotations
from typing import Dict, Any, List
from app.processors import BaseProcessor
from app.llm_controller import run_llm
from app.logger import get_logger
from app.structured_logger import log_step # NEW

logger = get_logger()

class ContextVerifier(BaseProcessor):
    """
    Analyzes gathered data vs user request to decide if more info is needed.
    """
    async def run(self, user_input: str, gathered_data: Dict[str, Any]) -> Dict[str, Any]:
        # Flatten gathered data for prompt
        data_str = "\n".join([f"{k}: {v}" for k, v in gathered_data.items()])
        
        log_step("context", "🔍 Verifying Context Completeness...")
        response_msg, _ = await run_llm(
            call_id="context_loop.verify_context",
            variables={
                "user_input": user_input,
                "gathered_data": data_str if data_str else "No data gathered yet."
            },
            llms=self.llms
        )
        
        result = self._parse_json(response_msg.content)
        if result.get("status") == "RETRY":
            missing = result.get('missing_info', [])
            log_step("context", f"❓ Missing Info: {', '.join(missing)}")
            if result.get('tool_calls'):
                log_step("context", f"🛠️ Scheduling {len(result['tool_calls'])} tool calls to fill gaps.")
        else:
             log_step("context", "✨ Context Verified! Ready to plan.")

        return result

class ContextReporter(BaseProcessor):
    """
    Synthesizes all gathered info into a final Context Report for the planner.
    """
    async def run(self, user_input: str, gathered_data: Dict[str, Any], memories: str) -> str:
        data_str = "\n".join([f"{k}: {v}" for k, v in gathered_data.items()])
        
        response_msg, _ = await run_llm(
            call_id="context_loop.finalize_context",
            variables={
                "user_input": user_input,
                "gathered_data": data_str,
                "memories": memories
            },
            llms=self.llms
        )
        payload = self._parse_json(response_msg.content)
        if isinstance(payload, dict) and payload.get("context_report"):
            return payload.get("context_report", "")
        return response_msg.content
