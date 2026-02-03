from __future__ import annotations
from typing import Dict, Any, List
from app.processors import BaseProcessor
from app.llm_controller import run_llm
from app.logger import get_logger

logger = get_logger()

class ScopeMemoryExtractor(BaseProcessor):
    """Extracts organic memories from user input during scope phase."""
    async def run(self, user_input: str) -> List[str]:
        # Simple extraction prompt or rule
        resp, _ = await run_llm(
            call_id="memory.extract", 
            variables={
                "user_input": user_input,
                "allowed_keys": "preferences, constraints, style",
                "rag_context": ""
            },
            llms=self.llms
        )
        # Parse list or text
        content = resp.content
        if "-" in content:
            return [line.strip().strip("- ") for line in content.split("\n") if line.strip().startswith("-")]
        return []
