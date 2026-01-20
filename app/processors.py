from __future__ import annotations
import json
from typing import List, Dict, Any, Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from app.prompt_compiler import builder
from app.logger import get_logger

logger = get_logger()

class BaseProcessor:
    def __init__(self, llm: ChatOpenAI):
        self.llm = llm

    def _parse_json(self, content: str) -> Dict[str, Any]:
        """Robust JSON parsing."""
        clean = content.strip()
        if clean.startswith("```json"):
            clean = clean.split("```json")[1]
        if clean.endswith("```"):
            clean = clean.rsplit("```", 1)[0]
        try:
            return json.loads(clean.strip())
        except Exception as e:
            logger.error(f"Failed to parse JSON: {e}")
            return {}

class ResearchGate(BaseProcessor):
    def run(self, user_request: str, context: str = "") -> Dict[str, Any]:
        result = builder.build(
            call_id="pipeline.research_gate",
            variables={
                "user_input": user_request,
                "context": context
            }
        )
        
        # For utility models, we often just send the system prompt + user message
        # But our specs now include "Input" sections in the prompt file itself?
        # Let's check our spec strategy.
        # Spec says: blocks=["pipeline/gates.research.md"]
        # And that file has "## Input \n User Request: {{user_input}}"
        # So the PromptBuilder returns a FULL string containing the input.
        # Thus, we should send it as a SystemMessage (or single HumanMessage)?
        # Usually utility prompts are best sent as SystemMessage.
        
        resp = self.llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        return self._parse_json(resp.content)

class InspirationGate(BaseProcessor):
    def run(self, user_request: str, context: str = "") -> Dict[str, Any]:
        result = builder.build(
            call_id="pipeline.inspiration_gate",
            variables={
                "user_input": user_request,
                "context": context
            }
        )
        resp = self.llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        return self._parse_json(resp.content)

class FactSynthesizer(BaseProcessor):
    def run(self, search_results: str) -> Dict[str, Any]:
        result = builder.build(
            call_id="pipeline.synthesize",
            variables={
                "facts": search_results
            }
        )
        resp = self.llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        return self._parse_json(resp.content)

class PatternExtractor(BaseProcessor):
    def run(self, samples: str) -> Dict[str, Any]:
        result = builder.build(
            call_id="pipeline.patterns",
            variables={
                "content_samples": samples
            }
        )
        resp = self.llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        return self._parse_json(resp.content)

class MemoryRater(BaseProcessor):
    def run(self, conversation_text: str, rag_context: str = "") -> List[Dict[str, Any]]:
        result = builder.build(
            call_id="pipeline.rating",
            variables={
                "conversation": conversation_text,
                "context": rag_context or "No project context."
            }
        )
        resp = self.llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        data = self._parse_json(resp.content)
        return data.get("memories", [])
