from __future__ import annotations
import json
from typing import List, Dict, Any, Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from app.prompt_compiler import builder
from app.logger import get_logger

logger = get_logger()

from app.llms import LLMs, select_model

class BaseProcessor:
    def __init__(self, llms: LLMs):
        self.llms = llms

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
        # T0 default check via select_model if needed, or simple default.
        # Plan says: research_gate -> T0
        # We can just use self.llms.t0
        llm = self.llms.t0
        
        result = builder.build(
            call_id="pipeline.research_gate",
            variables={
                "user_input": user_request,
                "context": context
            }
        )
        resp = llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        return self._parse_json(resp.content)

class InspirationGate(BaseProcessor):
    def run(self, user_request: str, context: str = "") -> Dict[str, Any]:
        # Gate -> T0 generally
        llm = self.llms.t0
        result = builder.build(
            call_id="pipeline.inspiration_gate",
            variables={
                "user_input": user_request,
                "context": context
            }
        )
        resp = llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        return self._parse_json(resp.content)

class FactSynthesizer(BaseProcessor):
    def run(self, search_results: str, packet: Dict[str, Any] = None) -> Dict[str, Any]:
        # Synthesize -> T1 usually, maybe T2
        # Use simple logic or select_model if we pass packet
        if packet:
            llm = select_model("synthesize", packet, self.llms)
        else:
            llm = self.llms.t1
            
        result = builder.build(
            call_id="pipeline.synthesize",
            variables={
                "facts": search_results
            }
        )
        resp = llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        return self._parse_json(resp.content)

class PatternExtractor(BaseProcessor):
    def run(self, samples: str) -> Dict[str, Any]:
        # T0/T1
        llm = self.llms.t0
        result = builder.build(
            call_id="pipeline.patterns",
            variables={
                "content_samples": samples
            }
        )
        resp = llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        return self._parse_json(resp.content)

class MemoryRater(BaseProcessor):
    def run(self, conversation_text: str, rag_context: str = "") -> List[Dict[str, Any]]:
        # T0
        llm = self.llms.t0
        result = builder.build(
            call_id="pipeline.rating",
            variables={
                "conversation": conversation_text,
                "context": rag_context or "No project context."
            }
        )
        resp = llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        data = self._parse_json(resp.content)
        return data.get("memories", [])

class QualityGate(BaseProcessor):
    def run(self, user_request: str, context: str, packet: Dict[str, Any] = None) -> Dict[str, Any]:
        # QA -> T0 normally, T2 for risky
        if packet:
            llm = select_model("qa_gate", packet, self.llms)
        else:
            llm = self.llms.t0
            
        result = builder.build(
            call_id="pipeline.qa",
            variables={
                "user_input": user_request,
                "context": context
            }
        )
        resp = llm.invoke([
            SystemMessage(content=result["final_prompt"])
        ])
        return self._parse_json(resp.content)

class ControlDecision(BaseProcessor):
    def run(self, packet: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main routing brain.
        Input: clean structured decision packet.
        Output: validated decision dict.
        """
        # Dynamic Model Selection
        llm = select_model("control_decision", packet, self.llms)
        
        # 0. Deterministic Override (Speed + Reliability)
        user_msg = packet.get("user_message", "").strip().lower()
        import re
        
        # Force EXECUTE on confirmation
        # Matches start of string with word boundary or punctuation
        if re.search(r"^\s*(confirm|approved|go ahead|do it|yes|proceed|execute)(\b|[.,!])", user_msg):
            logger.info("Deterministic Override: User confirmed execution.")
            return {
                "next_node": "build_prompt", # Skip right to execution
                "execution_mode": "EXECUTE",
                "approval_required": False,
                "awaiting_user": False,
                "skip_nodes": ["research_gate", "inspiration_gate", "synthesize", "extract_patterns"],
                "questions": [],
                "missing_fields": [],
                "reason": "Deterministic approval override"
            }
            
        # Stay in PROPOSE/COLLECTING on rejection/edit
        if re.search(r"^\s*(change|edit|not yet|no|wait|stop)(\b|[.,!])", user_msg):
             logger.info("Deterministic Override: User requested change/stop.")
             # Force back to propose or collecting? Letaries default to COLLECTING to get new info
             return {
                "next_node": "store_answer", # Ask what to change
                "execution_mode": "COLLECTING",
                "approval_required": True,
                "awaiting_user": True, # Wait for user input
                "skip_nodes": [],
                "questions": ["What changes would you like to make?"],
                "missing_fields": [],
                "reason": "Deterministic rejection override"
            }

        # GREETING HANDLER: Route simple greetings directly to build_prompt for response generation
        if re.search(r"^\s*(hi|hello|hey|good morning|good afternoon|good evening|howdy|greetings|yo|sup|what's up|whats up)(\b|[.,!?]|$)", user_msg):
            logger.info("Deterministic Override: Greeting detected, routing to build_prompt.")
            return {
                "next_node": "build_prompt",
                "execution_mode": "COLLECTING",
                "approval_required": False,
                "awaiting_user": False,
                "skip_nodes": ["research_gate", "inspiration_gate", "synthesize", "extract_patterns"],
                "questions": [],
                "missing_fields": [],
                "reason": "Greeting - direct response"
            }

        # 1. Build Prompt
        try:
            result = builder.build(
                call_id="controller",
                variables={
                    "execution_mode": packet.get("execution_mode", "COLLECTING"),
                    "user_message": packet.get("user_message", ""),
                    "missing_fields": packet.get("missing_fields", []),
                    "constraints": packet.get("constraints", [])
                }
            )
            prompt_text = result["final_prompt"]
        except Exception:
            # Fallback if registry not updated
            prompt_text = f"Analyze this state: {json.dumps(packet)}. Return JSON with next_node."

        try:
            resp = llm.invoke([
                SystemMessage(content=prompt_text),
                HumanMessage(content=packet.get("user_message", ""))
            ])
            data = self._parse_json(resp.content)
        except Exception as e:
            # ... existing fallback ...
            logger.error(f"Controller LLM failed: {e}")
            return self._fallback_decision(packet, error=str(e))
            
        # 2. Validation
        is_valid = self._validate_decision(data, packet)
        if not is_valid:
            logger.warning(f"Invalid controller decision: {data}")
            fallback = self._fallback_decision(packet, reason="Invalid Output")
            fallback["_meta"] = {"validation": "fail", "raw_output": data}
            return fallback

        data["_meta"] = {"validation": "pass"}
        return data

    def _validate_decision(self, data: Dict, packet: Dict) -> bool:
        """Ensure decision follows hard rules."""
        required_keys = ["next_node", "execution_mode", "approval_required"]
        if not all(k in data for k in required_keys):
            return False
            
        mode = data["execution_mode"]
        node = data["next_node"]
        appr = data["approval_required"]
        
        # Rule: EXECUTE mode cannot ask questions
        if mode == "EXECUTE" and data.get("questions"):
            return False
            
        # Rule: If approval_required, block generate/run_tools
        if appr and node in ["generate", "run_tools"]:
            return False
        
        # Rule: Prevent research loop - if research was already done, block research_gate
        if packet.get("research_done") and node == "research_gate":
            logger.warning("Validation: Blocking research_gate - research already done")
            return False
            
        # Rule: Prevent research loop - if research_attempts >= 1, block research_gate
        if packet.get("research_attempts", 0) >= 1 and node == "research_gate":
            logger.warning("Validation: Blocking research_gate - max attempts reached")
            return False
            
        return True

    def _fallback_decision(self, packet: Dict, reason: str = "") -> Dict:
        """Safe default: Route to build_prompt for response generation."""
        logger.warning(f"Controller fallback triggered: {reason}")
        return {
            "next_node": "build_prompt",  # Generate a response instead of empty store_answer
            "execution_mode": packet.get("execution_mode", "COLLECTING"),
            "approval_required": False,
            "awaiting_user": False,
            "skip_nodes": ["research_gate", "inspiration_gate", "synthesize", "extract_patterns"],
            "questions": [],
            "missing_fields": [],
            "reason": f"Fallback: {reason}"
        }
