"""
LLM Monitor Module
Provides callbacks for logging detailed LLM interaction metrics.
"""
from __future__ import annotations
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

class LLMMonitorCallback(BaseCallbackHandler):
    """
    Callback handler that logs detailed metrics for every LLM call.
    Logs prompts, model parameters, token usage, and latency to 'logs/llm_calls.log'.
    """

    def __init__(self, log_filename: str = "llm_calls.log"):
        """
        Initialize the LLM monitor.
        
        Args:
            log_filename: Name of the log file within the logs directory.
        """
        self.log_filename = log_filename
        self.base_dir = Path("logs") / "llm_calls"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.start_time = 0.0

    def _log(self, payload: Dict[str, Any]) -> None:
        """Write a log line to a per-chat file when available."""
        try:
            from app.context import get_conversation_id
            conversation_id = get_conversation_id()
        except Exception:
            conversation_id = None

        log_dir = self.base_dir / conversation_id if conversation_id else self.base_dir
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / self.log_filename
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with log_path.open("a", encoding="utf-8") as f:
            f.write(f"{timestamp} | {json.dumps(payload)}\n")

    def on_llm_start(
        self, 
        serialized: Dict[str, Any], 
        prompts: List[str], 
        **kwargs: Any
    ) -> None:
        """Run when LLM starts running."""
        self.start_time = time.time()
        
        model_name = "unknown"
        if serialized:
            model_name = serialized.get("kwargs", {}).get("model_name", 
                         serialized.get("id", ["unknown"])[-1])
            
        # Log minimal start info
        start_data = {
            "event": "start",
            "model": model_name,
            "prompt_preview": prompts[0][:100].replace("\n", "\\n") + "..." if prompts else "empty"
        }
        self._log(start_data)

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        """Run when LLM ends running."""
        duration = time.time() - self.start_time
        
        # Aggregate token usage
        token_usage = {}
        if response.llm_output and "token_usage" in response.llm_output:
            token_usage = response.llm_output["token_usage"]
            
        # Also check generation info if available (sometimes different for different providers)
        if not token_usage and response.generations:
             # Try to find usage in generation info
             for gen_list in response.generations:
                 for gen in gen_list:
                     if gen.generation_info and "token_usage" in gen.generation_info:
                         token_usage = gen.generation_info["token_usage"]
                         break
        
        model_name = response.llm_output.get("model_name", "unknown") if response.llm_output else "unknown"

        log_entry = {
            "event": "end",
            "model": model_name,
            "latency_sec": round(duration, 3),
            "usage": token_usage,
            # "generations": len(response.generations)
        }
        
        self._log(log_entry)

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        """Run when LLM errors."""
        duration = time.time() - self.start_time
        log_entry = {
            "event": "error",
            "error": str(error),
            "latency_sec": round(duration, 3)
        }
        self._log(log_entry)
