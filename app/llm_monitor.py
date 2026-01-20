"""
LLM Monitor Module
Provides callbacks for logging detailed LLM interaction metrics.
"""
from __future__ import annotations
import logging
import json
import time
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
        self.logger = self._setup_logger(log_filename)
        self.start_time = 0.0

    def _setup_logger(self, filename: str) -> logging.Logger:
        """Configure a dedicated file logger."""
        logger = logging.getLogger("llm_monitor")
        
        # Avoid adding duplicate handlers if re-initialized
        if logger.handlers:
            return logger
            
        logger.setLevel(logging.INFO)
        logger.propagate = False  # Don't bubble up to root logger
        
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)
        
        handler = logging.FileHandler(log_dir / filename, encoding='utf-8')
        formatter = logging.Formatter(
            '%(asctime)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        
        return logger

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
        self.logger.info(json.dumps(start_data))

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
        
        self.logger.info(json.dumps(log_entry))

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        """Run when LLM errors."""
        duration = time.time() - self.start_time
        log_entry = {
            "event": "error",
            "error": str(error),
            "latency_sec": round(duration, 3)
        }
        self.logger.info(json.dumps(log_entry))
