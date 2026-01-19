from __future__ import annotations
import json
from typing import List, Dict, Any, Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from app.prompts import load_prompt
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
        prompt = load_prompt("pipeline/gates.research")
        msg = f"User Request: {user_request}\nContext: {context}"
        
        resp = self.llm.invoke([
            SystemMessage(content=prompt),
            HumanMessage(content=msg)
        ])
        return self._parse_json(resp.content)

class InspirationGate(BaseProcessor):
    def run(self, user_request: str, context: str = "") -> Dict[str, Any]:
        prompt = load_prompt("pipeline/gates.inspiration")
        msg = f"User Request: {user_request}\nContext: {context}"
        
        resp = self.llm.invoke([
            SystemMessage(content=prompt),
            HumanMessage(content=msg)
        ])
        return self._parse_json(resp.content)

class FactSynthesizer(BaseProcessor):
    def run(self, search_results: str) -> Dict[str, Any]:
        prompt = load_prompt("pipeline/processors.synthesize")
        resp = self.llm.invoke([
            SystemMessage(content=prompt),
            HumanMessage(content=f"Search Results:\n{search_results}")
        ])
        return self._parse_json(resp.content)

class PatternExtractor(BaseProcessor):
    def run(self, samples: str) -> Dict[str, Any]:
        prompt = load_prompt("pipeline/processors.patterns")
        resp = self.llm.invoke([
            SystemMessage(content=prompt),
            HumanMessage(content=f"Inspiration Samples:\n{samples}")
        ])
        return self._parse_json(resp.content)

class MemoryRater(BaseProcessor):
    def run(self, conversation_text: str, rag_context: str = "") -> List[Dict[str, Any]]:
        prompt = load_prompt("pipeline/processors.rate")
        
        content = f"Conversation:\n{conversation_text}"
        if rag_context:
            content += f"\n\nRETRIEVED PROJECT KNOWLEDGE:\n{rag_context}"
            
        resp = self.llm.invoke([
            SystemMessage(content=prompt),
            HumanMessage(content=content)
        ])
        data = self._parse_json(resp.content)
        return data.get("memories", [])
