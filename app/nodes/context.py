from __future__ import annotations
from typing import Dict, Any, List
from app.processors import BaseProcessor
from app.llm_controller import run_llm
from app.logger import get_logger

logger = get_logger()

class ContextVerifier(BaseProcessor):
    """
    Analyzes gathered data vs user request to decide if more info is needed.
    """
    async def run(self, user_input: str, gathered_data: Dict[str, Any]) -> Dict[str, Any]:
        # Flatten gathered data for prompt
        data_str = "\n".join([f"{k}: {v}" for k, v in gathered_data.items()])
        
        response_msg, _ = await run_llm(
            call_id="context_loop.verify_context",
            variables={
                "user_input": user_input,
                "gathered_data": data_str if data_str else "No data gathered yet."
            },
            llms=self.llms
        )
        
        return self._parse_json(response_msg.content)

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
        
        return response_msg.content

