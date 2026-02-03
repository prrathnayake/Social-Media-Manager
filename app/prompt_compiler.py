from __future__ import annotations
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from app.logger import get_logger

logger = get_logger()

from app.context import ContextPolicy

@dataclass
class PromptSpec:
    """
    Recipe for building a specific prompt.
    Defines which blocks to include, in what order, and validation rules.
    """
    call_id: str
    blocks: List[str]  # List of filenames relative to prompts/ dir
    
    # Variable Contract
    required_vars: List[str] = field(default_factory=list)
    optional_vars: List[str] = field(default_factory=list)
    defaults: Dict[str, str] = field(default_factory=dict)
    
    # Context/Memory Configuration
    memory_policy: str = "strict" # Legacy validation string, can defer to ContextPolicy
    context_policy: Optional[ContextPolicy] = None # NEW: The strict firewall policy

    memory_domains: List[str] = field(default_factory=list) 
    
    model_role: str = "main"  # "main" or "utility"
    description: str = ""

class PromptRegistry:
    """
    Registry of all available prompt specifications.
    Maps call_id -> PromptSpec.
    """
    def __init__(self):
        self._specs: Dict[str, PromptSpec] = {}
        self._register_defaults()

    def register(self, spec: PromptSpec):
        self._specs[spec.call_id] = spec

    def get(self, call_id: str) -> PromptSpec:
        if call_id not in self._specs:
            raise KeyError(f"Unknown prompt call_id: {call_id}")
        return self._specs[call_id]

    def _register_defaults(self):
        """
        Register default specs for the agent.
        """
        # --- SCOPE GUARD ---
        self.register(PromptSpec(
            call_id="guard.scope",
            blocks=["system/base_utility.md", "system/guard.scope.md"],
            required_vars=["user_input"],
            memory_policy="off",
            context_policy=ContextPolicy.minimal(), # No context needed
            model_role="utility"
        ))

        # --- CONTROLLER ---
        self.register(PromptSpec(
            call_id="controller",
            blocks=["system/base_utility.md", "default/controller.md"], # In prompts/default/controller.md
            required_vars=["execution_mode", "user_message"],
            defaults={"missing_fields": "None"},
            context_policy=ContextPolicy.standard_chat(), # Needs recent turns
            model_role="utility"
        ))

        # --- INTENT CLARIFIER (Utility - Minimal Context) ---
        self.register(PromptSpec(
            call_id="intent.clarify",
            blocks=["system/base_utility.md", "default/intent_clarify.md"],
            required_vars=["user_text", "allowed_intents"],
            optional_vars=["last_question", "current_intent", "memory_keys"],
            defaults={"last_question": "", "current_intent": "", "memory_keys": []},
            context_policy=ContextPolicy.minimal(),  # No full state
            model_role="utility"
        ))

        # --- CONVERSATION HANDLING ---
        self.register(PromptSpec(
            call_id="conversation.respond",
            blocks=["system/base_main.md", "shared/soul.md", "default/conversation.md", "shared/final_response_json.md"],
            required_vars=["user_input"],
            optional_vars=["context"],
            defaults={"context": ""},
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))
        
        self.register(PromptSpec(
            call_id="conversation.clarify",
            blocks=["system/base_main.md", "shared/soul.md", "default/clarify.md", "shared/final_response_json.md"],
            required_vars=["user_input"],
            optional_vars=["topic"],
            defaults={"topic": "Unknown"},
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))

        # --- CREATIVE GENERATION ---
        self.register(PromptSpec(
            call_id="hooks.generate",
            blocks=[
                "system/base_main.md",
                "shared/soul.md",
                "shared/system_base.md",
                "components/hook.md",
                "shared/final_response_json.md"
            ],
            required_vars=["topic", "audience"],
            defaults={
                "global_instructions": "None",
                "format": "Text",
                "goal": "Viral Engagement",
                "count": "5",
                "topic": "General",
                "audience": "General Audience"
            },
            model_role="main"
        ))
        
        # --- MISSING SPECS RESTORED FOR GRAPH ---
        self.register(PromptSpec(
            call_id="social.generate_post",
            blocks=["system/base_main.md", "shared/soul.md", "shared/system_base.md", "default/main.solving.md", "shared/final_response_json.md"],
            optional_vars=["user_query", "creative_domain"],
            defaults={"job_type": "General"},
            context_policy=ContextPolicy.standard_chat(),
            model_role="main"
        ))
        
        self.register(PromptSpec(
            call_id="media.generate_image",
            blocks=["system/base_main.md", "shared/soul.md", "shared/system_base.md", "default/main.solving.md", "shared/final_response_json.md"],
            optional_vars=["user_query", "creative_domain"],
            context_policy=ContextPolicy(include_rag=True),
            model_role="content_gen"
        ))
        
        self.register(PromptSpec(
            call_id="brand.create_kit",
            blocks=["system/base_main.md", "shared/soul.md", "shared/system_base.md", "default/main.solving.md", "shared/final_response_json.md"], 
            optional_vars=["user_query", "creative_domain"],
            context_policy=ContextPolicy.standard_chat(),
            model_role="main"
        ))

        # --- PIPELINE GATES & PROCESSORS (Utility) ---
        self.register(PromptSpec(
            call_id="pipeline.research_gate",
            blocks=["system/base_utility.md", "default/pipeline/gates.research.md"],
            required_vars=["user_input", "context"],
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="pipeline.inspiration_gate",
            blocks=["system/base_utility.md", "default/pipeline/gates.inspiration.md"],
            required_vars=["user_input", "context"],
            model_role="utility"
        ))

        # --- CONTEXT LOOP (Deep Thinking) ---
        self.register(PromptSpec(
            call_id="context_loop.verify_context",
            blocks=["system/base_utility.md", "default/context_loop/verify.md"],
            required_vars=["user_input", "gathered_data"],
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="context_loop.finalize_context",
            blocks=["system/base_utility.md", "default/context_loop/finalize.md"],
            required_vars=["user_input", "gathered_data", "memories"],
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))

        # --- PLANNING LOOP (Deep Thinking) ---
        self.register(PromptSpec(
            call_id="planning_loop.classify",
            blocks=["system/base_utility.md", "default/planning_loop/classify.md"],
            required_vars=["context_report"],
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="planning_loop.draft",
            blocks=["system/base_utility.md", "default/planning_loop/draft.md"],
            required_vars=["context_report", "domain", "job_type"],
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="planning_loop.critic",
            blocks=["system/base_utility.md", "default/planning_loop/critic.md"],
            required_vars=["current_plan", "context_report", "internal_feedback"],
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="planning_loop.finalize",
            blocks=["system/base_utility.md", "default/planning_loop/finalize.md"],
            required_vars=["current_plan", "context_report"],
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="pipeline.synthesize",
            blocks=["system/base_utility.md", "default/pipeline/processors.synthesize.md"],
            required_vars=["facts"],
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="pipeline.patterns",
            blocks=["system/base_utility.md", "default/pipeline/processors.patterns.md"],
            required_vars=["content_samples"],
            model_role="utility"
        ))
        
        self.register(PromptSpec(
            call_id="pipeline.qa",
            blocks=["system/base_utility.md", "default/pipeline/gates.qa.md"],
            required_vars=["user_input", "context"],
            model_role="utility"
        ))

        # --- TOOL PROMPTS (Isolated, Minimal Context) ---
        self.register(PromptSpec(
            call_id="tool.vision.analyze",
            blocks=["system/base_utility.md", "tools/vision_analyze.md"],
            required_vars=["image_description", "instruction"],
            context_policy=ContextPolicy.minimal(),  
            model_role="utility"
        ))
        
        self.register(PromptSpec(
            call_id="tool.image_builder",
            blocks=["system/base_utility.md", "tools/image_prompt.md"],
            required_vars=["subject", "action", "scene", "style", "aspect_ratio"],
            optional_vars=["camera", "lighting", "must_keep", "must_avoid"],
            defaults={
                "global_instructions": "None",
                "camera": "Standard", 
                "lighting": "Natural",
                "must_keep": "None", 
                "must_avoid": "None"
            },
            context_policy=ContextPolicy(include_rag=True), 
            model_role="content_gen" 
        ))
        
        self.register(PromptSpec(
            call_id="tool.search.summarize",
            blocks=["system/base_utility.md", "tools/search_summarize.md"],
            required_vars=["search_results", "query"],
            context_policy=ContextPolicy.minimal(),  
            model_role="utility"
        ))
        
        # Deep research provider prompt (uses simple inline template)
        self.register(PromptSpec(
            call_id="tools.deep_research",
            blocks=[],  # Inline template - no external block file
            required_vars=["query"],
            context_policy=ContextPolicy.minimal(),  
            model_role="utility"
        ))

        # --- SPECIAL UTILITIES ---
        self.register(PromptSpec(
            call_id="naming.chat_title",
            blocks=["system/base_utility.md", "utility/naming_chat.md"],
            required_vars=["summary", "recent_messages"],
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="pipeline.rating",
            blocks=["system/base_utility.md", "default/pipeline/processors.rate.md"],
            required_vars=["conversation", "context"],
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="memory.extract",
            blocks=["system/base_utility.md", "default/memory_extract.md"],
            required_vars=["user_input", "allowed_keys", "rag_context"],
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="memory.summarize",
            blocks=["system/base_utility.md", "default/summarize.md"],
            required_vars=["conversation_text"],
            model_role="utility"
        ))

        self.register(PromptSpec(
            call_id="system.knowledge_router",
            blocks=["system/base_utility.md", "system/knowledge_router.md"],
            required_vars=["user_input", "rules_context"],
            context_policy=ContextPolicy.minimal(),
            model_role="utility"
        ))

        # --- MAIN AGENT SYSTEM PROMPT ---
        self.register(PromptSpec(
            call_id="agent.system",
            blocks=[
                "system/base_main.md",
                "shared/soul.md",
                "default/main.role.md",
                "domains/{creative_domain_lower}/role.md",
                "shared/memory_user.md",
                "default/main.environment.md",
                "domains/{creative_domain_lower}/brief_schema.md",
                "default/main.communication.md",
                "default/main.solving.md",
                "default/tools.md",
                "default/states.{prompt_state_lower}.md" 
            ],
            # required_vars list is optional for validation, but good practice
            required_vars=[
               "summary", "retrieved_docs", "organic_memories", "pinned_memories",
               "image_brief", "verified_notes", "design_patterns", "prompt_state_lower",
               "recent_messages", "user_input"
            ],
            defaults={
                "summary": "",
                "retrieved_docs": "",
                "organic_memories": "",
                "pinned_memories": "",
                "image_brief": "{}",
                "verified_notes": "",
                "design_patterns": "{}",
                "recent_messages": "",
                "prompt_state_lower": "gathering",
                "creative_domain_lower": "unknown"
            },
            model_role="main"
        ))

class PromptBuilder:
    """
    Compiles prompts based on PromptSpec.
    """
    def __init__(self, prompts_dir: Optional[str] = None):
        if prompts_dir:
            self.prompts_dir = prompts_dir
        else:
            self.prompts_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prompts")
        
        self.registry = PromptRegistry()

    def _load_block(self, path_template: str, variables: Dict[str, Any]) -> str:
        """
        Load a prompt block file. Supports variable interpolation in filenames.
        """
        try:
            clean_path = path_template.format(**variables)
            clean_path = clean_path.replace("/", os.sep).replace("\\", os.sep)
        except KeyError as e:
            raise ValueError(f"Missing variable for filename '{path_template}': {e}")

        full_path = os.path.join(self.prompts_dir, clean_path)
        if os.environ.get("DEBUG_PROMPTS") == "1":
            logger.debug(f"Prompt block path: {full_path}")
        
        if not os.path.exists(full_path):
             raise FileNotFoundError(f"Prompt block not found: {full_path}")
             
        with open(full_path, "r", encoding="utf-8") as f:
            return f.read().strip()

    def build(self, call_id: str, variables: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Builds the prompt string and metadata.
        """
        if variables is None:
            variables = {}

        spec = self.registry.get(call_id)
        logger.info(f"Building prompt for {call_id} (Role: {spec.model_role})")

        # 0. Apply Defaults
        final_vars = spec.defaults.copy()
        final_vars.update(variables)

        # 1. Validate required variables
        missing = [v for v in spec.required_vars if v not in final_vars]
        if missing:
            logger.error(f"PromptBuilder.build({call_id}) missing vars: {missing}")
            logger.error(f"PromptBuilder.build({call_id}) final_vars keys: {list(final_vars.keys())}")
            raise ValueError(f"Missing required variables for {call_id}: {missing}")

        # 2. Load and Assemble Blocks
        parts = []
        files_used = []
        
        for block_path in spec.blocks:
            try:
                content = self._load_block(block_path, final_vars)
                parts.append(content)
                files_used.append(block_path)
            except FileNotFoundError as e:
                logger.error(f"Failed to load block {block_path}: {e}")
                raise e

        raw_prompt = "\n\n".join(parts)

        # 3. Render Variables
        final_prompt = self._render(raw_prompt, final_vars)

        # 4. Construct Result
        import hashlib
        prompt_hash = hashlib.md5(final_prompt.encode("utf-8")).hexdigest()

        # --- STRUCTURED AUDIT LOGGING (Production Grade) ---
        try:
            from app.config import settings
            import json as json_lib
            log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
            if not os.path.exists(log_dir):
                os.makedirs(log_dir, exist_ok=True)
            
            log_file = os.path.join(log_dir, "prompts.log")
            
            import datetime
            timestamp = datetime.datetime.now().isoformat()
            
            # Structured log entry (no raw content unless DEBUG_PROMPTS=1)
            raw_prompt = final_prompt
            if os.environ.get("DEBUG_PROMPTS") != "1" or settings.privacy_mode:
                raw_prompt = "[REDACTED]"

            log_entry = {
                "timestamp": timestamp,
                "call_id": call_id,
                "model_role": spec.model_role,
                "blocks_used": files_used,
                "variables_used": list(final_vars.keys()),
                "prompt_hash": prompt_hash,
                "raw_prompt": raw_prompt,
                "token_estimate": len(final_prompt) // 4,  # Rough estimate
                "policy_id": spec.context_policy.__class__.__name__ if spec.context_policy else "None"
            }
            
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json_lib.dumps(log_entry) + "\n")
            
            # Raw prompt only in debug mode
            if os.environ.get("DEBUG_PROMPTS") == "1" and not settings.privacy_mode:
                debug_file = os.path.join(log_dir, "prompts_debug.log")
                with open(debug_file, "a", encoding="utf-8") as f:
                    f.write(f"\n{'='*40}\n")
                    f.write(f"CALL_ID: {call_id}\n")
                    f.write(f"{'-'*40}\n")
                    f.write(final_prompt)
                    f.write(f"\n{'='*40}\n")
        except Exception as e:
            logger.warning(f"Failed to log prompt: {e}")

        return {
            "final_prompt": final_prompt,
            "model_role": spec.model_role,
            "meta": {
                "call_id": call_id,
                "files_used": files_used,
                "variables_used": list(final_vars.keys()),
                "prompt_hash": prompt_hash,
                "memory_policy": spec.memory_policy,
                "memory_domains": spec.memory_domains
            }
        }

    def _render(self, template: str, variables: Dict[str, Any]) -> str:
        """
        Replace {{placeholders}} with variable values.
        Strict validation: fails if placeholders remain.
        """
        result = template
        for k, v in variables.items():
            pattern = f"{{{{{k}}}}}"
            if pattern in result:
                result = result.replace(pattern, str(v))

        leftovers = re.findall(r"\{\{([a-zA-Z0-9_]+)\}\}", result)
        if leftovers:
            unique_leftovers = list(set(leftovers))
            raise ValueError(f"Unresolved placeholders in prompt: {unique_leftovers}")

        return result

# Singleton instance
builder = PromptBuilder()
