from __future__ import annotations
import json
import asyncio
import random
import time
import os
from datetime import datetime
from datetime import datetime
from typing import List, Dict, Any, Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from app.prompt_compiler import builder
from app.logger import get_logger

logger = get_logger()

from app.config import settings
from app.llms import LLMs, select_model
from app.llm_controller import run_llm

class BaseProcessor:
    def __init__(self, llms: LLMs):
        self.llms = llms

    def _parse_json(self, content: str) -> Dict[str, Any]:
        """Robust JSON parsing with repair."""
        import re
        clean = content.strip()
        # 1. Remove Markdown
        if clean.startswith("```json"):
            clean = clean.split("```json")[1]
        elif clean.startswith("```"):
             clean = clean.split("```")[1]
        if clean.endswith("```"):
            clean = clean.rsplit("```", 1)[0]
        
        clean = clean.strip()
        
        try:
            return json.loads(clean)
        except Exception:
            # 2. Balanced Brace Extraction
            # Find the first '{' and then find its matching '}'
            start = clean.find('{')
            if start != -1:
                brace_count = 0
                for i in range(start, len(clean)):
                    if clean[i] == '{':
                        brace_count += 1
                    elif clean[i] == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            # Found the matching closing brace
                            candidate = clean[start:i+1]
                            try:
                                return json.loads(candidate)
                            except Exception:
                                break
            
            logger.error(f"Failed to parse JSON: {content[:100]}...")
            return {}


# --- ALLOWED INTENTS FOR CLARIFIER ---
ALLOWED_INTENTS = [
    "BRAND_DESIGN_PACKAGE", "IMAGE_GENERATION", "POST_CREATION", 
    "NEWS_POST", "SCHEDULE_POST", "UTILITY_FILE_OP", "CHAT_ONLY"
]

# --- AMBIGUITY DETECTION ---
AMBIGUOUS_PATTERNS = {"1", "2", "3", "a", "b", "c", "yes", "no", "both", "same", 
                      "do it", "ok", "that one", "first", "second", "either"}

def needs_intent_clarification(user_text: str, confidence: float) -> bool:
    """Check if we need to run the intent clarifier."""
    text_lower = user_text.lower().strip()
    
    # Trigger conditions
    if confidence < 0.8:
        return True
    if text_lower in AMBIGUOUS_PATTERNS:
        return True
    if len(text_lower) < 10 and not text_lower.startswith("/"):
        return True
    
    return False


class IntentClarifier(BaseProcessor):
    """
    Lightweight LLM call to classify ambiguous user messages.
    Only runs when ambiguity is detected.
    """
    
    async def run(self, user_text: str, last_question: str = "", 
            current_intent: str = "", memory_keys: List[str] = None) -> Dict[str, Any]:
        """
        Classify user message and extract mapped answer if applicable.
        Returns: {intent, confidence, user_act, mapped_answer, needs_clarification, clarifying_question}
        """
        response_msg, meta = await run_llm(
            call_id="intent.clarify",
            variables={
                "user_text": user_text[:500],  # Truncate for safety
                "last_question": last_question[:300] if last_question else "",
                "current_intent": current_intent or "None",
                "memory_keys": memory_keys[:5] if memory_keys else [],
                "allowed_intents": ALLOWED_INTENTS
            },
            llms=self.llms
        )
        
        parsed = self._parse_json(response_msg.content)
        
        # Validate required fields with defaults
        return {
            "intent": parsed.get("intent", current_intent or "CHAT_ONLY"),
            "confidence": parsed.get("confidence", 0.5),
            "user_act": parsed.get("user_act", "NEW_TASK"),
            "mapped_answer": parsed.get("mapped_answer", {}),
            "needs_clarification": parsed.get("needs_clarification", False),
            "clarifying_question": parsed.get("clarifying_question", "")
        }

class ResearchGate(BaseProcessor):
    async def run(self, user_request: str, context: str = "") -> Dict[str, Any]:
        response_msg, meta = await run_llm(
            call_id="pipeline.research_gate",
            variables={
                "user_input": user_request,
                "context": context
            },
            llms=self.llms
        )
        return self._parse_json(response_msg.content)

class InspirationGate(BaseProcessor):
    async def run(self, user_request: str, context: str = "") -> Dict[str, Any]:
        response_msg, meta = await run_llm(
            call_id="pipeline.inspiration_gate",
            variables={
                "user_input": user_request,
                "context": context
            },
            llms=self.llms
        )
        return self._parse_json(response_msg.content)

class FactSynthesizer(BaseProcessor):
    async def run(self, search_results: str) -> Dict[str, Any]:
        response_msg, meta = await run_llm(
            call_id="pipeline.synthesize",
            variables={
                "facts": search_results
            },
            llms=self.llms
        )
        return self._parse_json(response_msg.content)

class PatternExtractor(BaseProcessor):
    async def run(self, samples: str) -> Dict[str, Any]:
        response_msg, meta = await run_llm(
            call_id="pipeline.patterns",
            variables={
                "content_samples": samples
            },
            llms=self.llms
        )
        return self._parse_json(response_msg.content)

class MemoryRater(BaseProcessor):
    # General keys for all domains
    COMMON_KEYS = {
        "audience", "platform_default", "tone_preference", "budget_tier"
    }
    
    # Domain-specific keys
    DOMAIN_ALLOWED_KEYS = {
        "BRANDING": {"brand_colors", "logo_style", "typography_preference", "brand_values", "visual_aesthetic"},
        "DESIGN": {"preferred_aspect_ratio", "design_style", "color_usage", "layout_preference"},
        "SOCIAL_CONTENT": {"caption_length", "emoji_usage", "hashtag_strategy", "posting_time"},
        "ECOMMERCE": {"pricing_display", "feature_emphasis", "cta_style"},
        "ADVERTISING": {"hook_style", "offer_format", "compliance_rules"},
        "COPYWRITING": {"voice_tone", "sentence_length", "formatting_preference"}
    }
    
    BLOCKED_PATTERNS = [
        "option", "selected", "confirm", "next steps", "deliverables", 
        "timeline", "plan", "go with", "proceed", "yes", "no", "thanks"
    ]

    async def run(self, conversation_text: str, rag_context: str = "", domain: str = "UNKNOWN") -> List[Dict[str, Any]]:
        rag_context = rag_context or "No project context available."
        
        # Resolve Allowed Keys for this Domain
        # Base keys + Domain keys
        allowed = set(self.COMMON_KEYS)
        if domain in self.DOMAIN_ALLOWED_KEYS:
            allowed.update(self.DOMAIN_ALLOWED_KEYS[domain])
        
        try:
            response_msg, meta = await run_llm(
                call_id="memory.extract",
                variables={
                    "user_input": conversation_text,
                    "rag_context": rag_context,
                    "allowed_keys": list(allowed),
                    "domain": domain
                },
                llms=self.llms
            )
            data = self._parse_json(response_msg.content)
            
            # Support both new 'memories' format and legacy 'candidates' for backward compat
            candidates = data.get("memories", data.get("candidates", []))
            
            validated_memories = []
            conflicting_memories = []
            
            for cand in candidates:
                cand.setdefault("source", "user") 
                
                if self._validate_candidate(cand, conversation_text, allowed):
                    mem_obj = {
                        "content": cand.get("content", f"{cand.get('key')}: {cand.get('value')}"),
                        "type": cand.get("type", "preference"), 
                        "importance": cand.get("importance", 3),
                        "source": cand.get("source", "user"),
                        "domain_scope": domain, # Tag with domain
                        "scope": cand.get("scope", "PROJECT") # Default to PROJECT if not specified
                    }
                    validated_memories.append(mem_obj)
                    
            return {
                "new": validated_memories,
                "conflicts": conflicting_memories
            }
        except Exception as e:
            logger.error(f"Memory extraction failed: {e}")
            return {"new": [], "conflicts": []}

    def _validate_candidate(self, cand: Dict, user_text: str, allowed_keys: set) -> bool:
        """Hard Gate logic."""
        source = cand.get("source", "user")
        
        # === RAG SOURCE VALIDATOR ===
        if source == "rag":
            if not cand.get("content"): return False
            return True

        # === USER SOURCE VALIDATOR ===
        key = cand.get("key")
        if not key and ":" in cand.get("content", ""):
                key = cand["content"].split(":")[0].strip()
        
        value = cand.get("value", "").lower()
        if not value and ":" in cand.get("content", ""):
                value = cand["content"].split(":")[1].strip().lower()

        quote = cand.get("source_quote", "").strip()
        
        # 1. Key Check
        if key not in allowed_keys:
            return False
            
        # 2. Blocklist Check
        if any(bad in value for bad in self.BLOCKED_PATTERNS):
            logger.warning(f"Memory Gate: Rejected blocked content '{value}'")
            return False
        
        # 3. Confidence Check (minimum 0.75)
        confidence = cand.get("confidence", 0.0)
        if confidence < 0.75:
            logger.warning(f"Memory Gate: Rejected low confidence {confidence}")
            return False
            
        # 4. Source Quote Integrity (Hallucination Check)
        # If source_quote is provided, verify it exists in the original user text
        if quote and quote.lower() not in user_text.lower():
            logger.warning(f"Memory Gate: Rejected hallucinated quote '{quote}'")
            return False
            
        return True


class KnowledgeRouter(BaseProcessor):
    """
    Analyzes user input to determine which Global Knowledge folders are relevant.
    Enforces governance rules defined in KNOWLEDGE_MANIFEST.md.
    """
    def __init__(self, llm_client):
        super().__init__(llm_client)
        from app.config import settings
        self.knowledge_dir = settings.knowledge_dir
        self.manifest = self._load_manifest()

    def _load_manifest(self) -> Dict[str, Any]:
        """Load and parse the knowledge manifest."""
        manifest_path = os.path.join(self.knowledge_dir, "KNOWLEDGE_MANIFEST.md")
        if not os.path.exists(manifest_path):
            return {}
            
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                content = f.read()
            # Basic JSON extraction from markdown code block
            # Assumes format: ```json\n{...}\n```
            if "```json" in content:
                json_str = content.split("```json")[1].split("```")[0].strip()
                return json.loads(json_str)
            return {}
        except Exception as e:
            logger.error(f"Failed to load Knowledge Manifest: {e}")
            return {}

    def get_available_categories(self) -> List[str]:
        """List subfolders in knowledge dir."""
        if not os.path.exists(self.knowledge_dir):
            return []
        
        folders = []
        for name in os.listdir(self.knowledge_dir):
            path = os.path.join(self.knowledge_dir, name)
            if os.path.isdir(path):
                folders.append(name)
        return folders

    async def run(self, user_input: str) -> Dict[str, Any]:
        """Returns List[str] of categories or Dict with debug info."""
        available = self.get_available_categories()
        if not available:
            return []
            
        # Build context from Manifest
        rules_context = []
        for cat in available:
            meta = self.manifest.get(cat, {})
            # Decay check - 90 days
            last_reviewed = meta.get("last_reviewed", "2024-01-01")
            try:
                reviewed_dt = datetime.strptime(last_reviewed, "%Y-%m-%d")
                days_diff = (datetime.now() - reviewed_dt).days
                is_stale = days_diff > 90
            except:
                is_stale = False
                
            entry = f"- {cat}: {meta.get('purpose', 'No description')}"
            if meta.get("triggers"):
                entry += f"\n  TRIGGERS: {', '.join(meta['triggers'])}"
            if meta.get("forbidden"):
                entry += f"\n  FORBIDDEN: {', '.join(meta['forbidden'])}"
            if is_stale:
                entry += " [WARNING: STALE]"
                
            rules_context.append(entry)

        system_prompt = (
            "You are a Knowledge Governance Librarian. Your goal is to select the exact right knowledge folders for the user's request, respecting all governance rules.\n\n"
            "AVAILABLE KNOWLEDGE SETS:\n"
            f"{chr(10).join(rules_context)}\n\n"
            "INSTRUCTIONS:\n"
            "1. Analyze the user request against the TRIGGERS and FORBIDDEN rules.\n"
            "2. Select ONLY folders where triggers match and context is NOT forbidden.\n"
            "3. Provide specific reasoning for each selection.\n"
            "4. Return a JSON object with 'relevant_categories' (list) and 'reasoning' (string).\n"
            "Example: {\"relevant_categories\": [\"ad_compliance\"], \"reasoning\": \"User mentions Facebook Ads...\"}"
        )
        
        try:
            response_msg, _ = await run_llm(
                call_id="knowledge.route",
                variables={
                    "user_input": user_input,
                    "system_prompt": system_prompt
                },
                llms=self.llms,
                response_format={"type": "json_object"}
            )
            
            data = self._parse_json(response_msg.content)
            selected = data.get("relevant_categories", [])
            
            # Filter valid
            valid = [c for c in selected if c in available]
            
            # --- PRIORITY SORTING ---
            # Lower number = Higher priority
            def get_priority(cat):
                return self.manifest.get(cat, {}).get("priority", 99)
            
            valid.sort(key=get_priority)
            
            if valid:
                logger.info(f"Knowledge Router: {valid} | Reason: {data.get('reasoning')}")
                
            # Explainability Log (Internal)
            if data.get("reasoning"):
                # Ideally write to a governance log
                pass
                
            return valid
            
        except Exception as e:
            logger.warning(f"Knowledge routing failed: {e}")
            return []


class QualityGate(BaseProcessor):
    async def run(self, user_request: str, context: str) -> Dict[str, Any]:
        response_msg, meta = await run_llm(
            call_id="pipeline.qa",
            variables={
                "user_input": user_request,
                "context": context
            },
            llms=self.llms
        )
        return self._parse_json(response_msg.content)

class ControlDecision(BaseProcessor):
    async def run(self, packet: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main routing brain.
        Input: clean structured decision packet.
        Output: validated decision dict.
        """
        user_msg = packet.get("user_message", "").strip().lower()
        import re
        
        current_mode = packet.get("execution_mode", "COLLECTING")
        clarification_attempts = packet.get("clarification_attempts", 0)
        last_intent_id = packet.get("intent_id", "")
        
        # Calculate Intent Hash (Simple content hash for now, effectively "turn context")
        import hashlib
        current_intent_id = hashlib.md5(user_msg.encode()).hexdigest()
        
        # RESET LOGIC: If intent changed significantly (here just using message hash as proxy for turn), 
        # reset clarification count. Ideally this should be semantic.
        # For now, we rely on the graph state passing the stored intent_id.
        # If the *controller* decides it's a new intent, it updates the state.
        
        # Hybrid Confidence Factors (Defaults)
        llm_conf = 0.0
        
        # --- 0. DETERMINISTIC INTENT OVERRIDES (Highest Priority) ---
        
        # Override 0: LATCH FORCE
        if packet.get("intent_confirmed"):
             logger.info("Deterministic Override: Intent already confirmed (Latch).")
             return {
                "next_node": "build_prompt",
                "execution_mode": "EXECUTE",
                "approval_required": False,
                "awaiting_user": False,
                "intent_confirmed": True,
                "skip_nodes": ["research_gate", "inspiration_gate", "synthesize", "extract_patterns"],
                "questions": [],
                "reason": "Latch override"
            }
        
        # Override 1: CONFIRMATION
        if re.search(r"^\s*(confirm|approved|go ahead|do it|yes|proceed|execute)(\b|[.,!])", user_msg):
            logger.info("Deterministic Override: User confirmed execution.")
            return {
                "next_node": "build_prompt", 
                "execution_mode": "EXECUTE",
                "approval_required": False,
                "awaiting_user": False,
                "intent_confirmed": True, # LATCH
                "skip_nodes": ["research_gate", "inspiration_gate", "synthesize", "extract_patterns"],
                "questions": [],
                "missing_fields": [],
                "reason": "Deterministic approval override"
            }
            
        # Override 2: CHANGE/STOP
        if re.search(r"^\s*(change|edit|not yet|no|wait|stop)(\b|[.,!])", user_msg):
            logger.info("Deterministic Override: User requested change/stop.")
            return {
                "next_node": "store_answer", 
                "execution_mode": "COLLECTING",
                "approval_required": True,
                "awaiting_user": True,
                "intent_confirmed": False, # UNLATCH
                "skip_nodes": [],
                "questions": ["What changes would you like to make?"],
                "missing_fields": [],
                "reason": "Deterministic rejection override"
            }

        # Override 3: GREETING
        if re.search(r"^\s*(hi|hello|hey|good morning|howdy|greetings)(\b|[.,!?]|$)", user_msg):
            logger.info("Deterministic Override: Greeting detected.")
            return {
                "next_node": "build_prompt",
                "execution_mode": "COLLECTING",
                "approval_required": False,
                "awaiting_user": False,
                "skip_nodes": ["research_gate", "inspiration_gate", "synthesize"],
                "questions": [],
                "reason": "Greeting - direct response"
            }
            
        # --- 1. TRAFFIC LIGHT ENFORCEMENT ---
        if current_mode == "EXECUTE" or packet.get("intent_confirmed"):
             if any(k in user_msg for k in ["research", "search", "find data", "look up", "gather info"]):
                  logger.info("Traffic Light: GREEN -> YELLOW (Research Override Requested)")
                  pass 
             else:
                 logger.info("Traffic Light: GREEN (Execution Pipeline Force)")
                 return {
                    "next_node": "build_prompt",
                    "execution_mode": "EXECUTE",
                    "approval_required": False,
                    "awaiting_user": False,
                    "intent_confirmed": True,
                    "skip_nodes": ["research_gate", "inspiration_gate", "synthesize"],
                    "questions": [],
                    "reason": "Forced execution pipeline"
                }

        # --- 2. LLM DECISION ---
        max_retries = 3
        
        for attempt in range(max_retries):
            try:
                constraints = packet.get("constraints", [])
                if packet.get("inspiration_done"):
                    constraints.append("Block inspiration_gate (already done).")
                if packet.get("research_done"):
                    constraints.append("Block research_gate (already done).")
                
                run_vars = {
                    "execution_mode": current_mode,
                    "user_message": user_msg,
                    "constraints": constraints,
                    "clarification_attempts": clarification_attempts,
                    "intent_id": current_intent_id
                }
                
                if attempt > 0:
                     logger.warning(f"ControlDecision Retry {attempt}/{max_retries} (Jittering)")
                     await asyncio.sleep(random.uniform(0.15, 0.40))
                     strict_instruction = "\n\nCRITICAL: Previous response was invalid. Output MUST be a single valid JSON object. No markdown. No text."
                     run_vars["user_message"] = user_msg + strict_instruction

                response_msg, meta = await run_llm(
                    call_id="control_decision", # Ensure accurate call_id
                    variables=run_vars,
                    llms=self.llms
                )
                
                clean_content = response_msg.content.strip()
                data = self._parse_json(clean_content)
                
                REQUIRED_KEYS = {"next_node", "execution_mode", "approval_required", "awaiting_user"}
                ALLOWED_KEYS = REQUIRED_KEYS | {"questions", "missing_fields", "confidence", "reason", "scratch", "skip_nodes", "intent_confirmed", "intent_id", "creative_domain", "job_type", "domain_brief_patch"}
                
                missing = [k for k in REQUIRED_KEYS if k not in data]
                if missing:
                    raise ValueError(f"Missing required keys: {missing}")
                
                extras = [k for k in data.keys() if k not in ALLOWED_KEYS]
                if extras:
                    logger.warning(f"ControlDecision: Filtering out unexpected keys: {extras}")
                    data = {k: v for k, v in data.items() if k in ALLOWED_KEYS}

                break
                
            except Exception as e:
                raw_content = response_msg.content if 'response_msg' in locals() else "N/A"
                self._log_invalid_output(raw_content, str(e))
                
                if attempt == max_retries - 1:
                    logger.error(f"Controller exhausted retries: {e}. Using fallback.")
                    return self._fallback_decision(packet, reason=f"Controller Error: {str(e)}")
                
                logger.warning(f"ControlDecision Attempt {attempt+1} failed: {e}. Retrying...")
            
        # --- 3. POST-LLM VALIDATION ---
        if data.get("execution_mode") == "EXECUTE" and data.get("approval_required"):
             logger.warning("Controller wanted EXECUTE but approval_required is True. Downgrading to PROPOSE.")
             data["execution_mode"] = "PROPOSE"
             data["next_node"] = "store_answer"
             
        if data.get("execution_mode") == "PROPOSE":
             data["next_node"] = "store_answer"
             
        node = data.get("next_node")
        if packet.get("research_done") and node == "research_gate":
             logger.warning("Controller tried research loop. Forcing store_answer.")
             data["next_node"] = "store_answer"
        
        if packet.get("inspiration_done") and node == "inspiration_gate":
             logger.warning("Controller tried inspiration loop. Forcing store_answer.")
             data["next_node"] = "store_answer"

        is_valid = self._validate_decision(data, packet)
        if not is_valid:
            logger.warning(f"Invalid controller decision: {data}")
            fallback = self._fallback_decision(packet, reason="Invalid Output")
            fallback["_meta"] = {"validation": "fail", "raw_output": data}
            return fallback

        final_confidence = float(data.get("confidence", 0.5))
        data["confidence"] = final_confidence
        data["intent_id"] = current_intent_id
        
        if data.get("questions"):
            if clarification_attempts >= 1:
                if final_confidence < 0.8:
                     logger.warning("Control: Max clarification reached & Low Confidence. Forcing Assumption.")
                     data["execution_mode"] = "EXECUTE"
                     data["next_node"] = "build_prompt"
                     data["questions"] = []
                     data["approval_required"] = False
                     
                     assumption = f"User intent unclear after 1 attempt. Proceeding with best guess based on keywords: {user_msg[:50]}..."
                     logger.info(f"ASSUMPTION_LOG: {assumption}")
                     data["scratch"] = {"assumption": assumption}
                     
            else:
                pass

        data["_meta"] = {"validation": "pass"}
        return data

    def _log_invalid_output(self, raw_content: str, error: str):
        """Log invalid controller output with redaction."""
        try:
            log_dir = os.path.join(os.getcwd(), "logs")
            os.makedirs(log_dir, exist_ok=True)
            log_path = os.path.join(log_dir, "invalid_controller.log")
            
            redacted = raw_content[:500] # Truncate
            
            entry = {
                "timestamp": datetime.now().isoformat(),
                "error": error,
                "content_preview": redacted
            }
            
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            logger.error(f"Failed to log invalid output: {e}")

    def _validate_decision(self, data: Dict, packet: Dict) -> bool:
        """Ensure decision follows hard rules."""
        required_keys = ["next_node", "execution_mode", "approval_required"]
        if not all(k in data for k in required_keys):
            return False
            
        mode = data["execution_mode"]
        node = data["next_node"]
        appr = data["approval_required"]
        
        if mode == "EXECUTE" and data.get("questions"):
            return False
            
        if appr and node in ["generate", "run_tools"]:
            return False
        
        if packet.get("research_done") and node == "research_gate":
            logger.warning("Validation: Blocking research_gate - research already done")
            return False
            
        if packet.get("research_attempts", 0) >= 1 and node == "research_gate":
            logger.warning("Validation: Blocking research_gate - max attempts reached")
            return False
            
        if packet.get("execution_mode") == "COLLECTING" and mode == "EXECUTE":
            logger.warning("Validation: Invalid jump COLLECTING -> EXECUTE. Must PROPOSE first.")
            return False
            
        if mode == "PROPOSE" and not appr:
            logger.warning("Validation: PROPOSE mode must have approval_required=True.")
            return False
            
        if mode == "EXECUTE" and node in ["research_gate", "inspiration_gate", "synthesize", "extract_patterns"]:
            logger.warning(f"Validation: Blocked {node} in EXECUTE mode.")
            return False
            
        return True

    def _fallback_decision(self, packet: Dict, reason: str = "") -> Dict:
        """Safe default: Route to build_prompt for response generation."""
        logger.warning(f"Controller fallback triggered: {reason}")
        return {
            "next_node": "build_prompt", 
            "execution_mode": packet.get("execution_mode", "COLLECTING"),
            "approval_required": False,
            "awaiting_user": False,
            "skip_nodes": ["research_gate", "inspiration_gate", "synthesize", "extract_patterns"],
            "questions": [],
            "missing_fields": [],
            "confidence": 0.0,
            "reason": f"Fallback: {reason}"
        }
