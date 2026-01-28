from dataclasses import dataclass
from typing import Dict, Any, Optional
from langchain_openai import ChatOpenAI
from app.config import settings, Settings
from app.logger import get_logger
from app.model_policy import ModelPolicy, LLMTier

logger = get_logger()

@dataclass(frozen=True)
class LLMs:
    """
    Immutable container for the various LLM tiers.
    
    Attributes:
        t0: Fast/Cheap model (gpt-4o-mini).
        t1: Mid-range model (gpt-4o).
        t2: High-end model (strong_model / o1).
    """
    t0: Any # GuardedChatOpenAI
    t1: Any
    t2: Any
    
    @property
    def utility(self) -> Any: return self.t0
    @property
    def chat(self) -> Any: return self.t1
    @property
    def strong(self) -> Any: return self.t2

from app.llm_monitor import LLMMonitorCallback
from app.policy.guard import PolicyGuard
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, AIMessage

class GuardedChatOpenAI:
    """Wrapper that enforces PolicyGuard on input/output."""
    def __init__(self, llm: ChatOpenAI):
        self.llm = llm

    def invoke(self, input: Any, config: Optional[Dict] = None, **kwargs: Any) -> Any:
        messages = self._sanitize_input(input)
        response = self.llm.invoke(messages, config, **kwargs)
        return self._sanitize_output(response)

    async def ainvoke(self, input: Any, config: Optional[Dict] = None, **kwargs: Any) -> Any:
        messages = self._sanitize_input(input)
        response = await self.llm.ainvoke(messages, config, **kwargs)
        return self._sanitize_output(response)
        
    def bind_tools(self, tools: list) -> 'GuardedRunnable':
        bound = self.llm.bind_tools(tools)
        return GuardedRunnable(bound)

    def _sanitize_input(self, input: Any) -> list:
        messages = input if isinstance(input, list) else [HumanMessage(content=str(input))]
        sanitized = []
        for m in messages:
            if isinstance(m.content, str):
                safe, _ = PolicyGuard.sanitize(m.content)
                sanitized.append(type(m)(content=safe))
            else:
                sanitized.append(m)
        return sanitized

    def _sanitize_output(self, response: Any) -> Any:
        if isinstance(response, AIMessage) and isinstance(response.content, str):
            safe, _ = PolicyGuard.filter_output(response.content)
            response.content = safe
        return response

class GuardedRunnable:
    """Wrapper for RunnableBinding result of bind_tools."""
    def __init__(self, runnable):
        self.runnable = runnable
        
    def invoke(self, input: Any, config: Optional[Dict] = None, **kwargs: Any) -> Any:
        # Re-use logic if possible, or duplicate for now
        # Ideally mixin, but simple duplication is safer for this refactor
        messages = input if isinstance(input, list) else [HumanMessage(content=str(input))]
        sanitized = []
        for m in messages:
            if isinstance(m.content, str):
                safe, _ = PolicyGuard.sanitize(m.content)
                sanitized.append(type(m)(content=safe))
            else:
                sanitized.append(m)
                
        response = self.runnable.invoke(sanitized, config, **kwargs)
        
        if isinstance(response, AIMessage) and isinstance(response.content, str):
            safe, _ = PolicyGuard.filter_output(response.content)
            response.content = safe
        return response

    async def ainvoke(self, input: Any, config: Optional[Dict] = None, **kwargs: Any) -> Any:
        messages = input if isinstance(input, list) else [HumanMessage(content=str(input))]
        sanitized = []
        for m in messages:
            if isinstance(m.content, str):
                safe, _ = PolicyGuard.sanitize(m.content)
                sanitized.append(type(m)(content=safe))
            else:
                sanitized.append(m)
                
        response = await self.runnable.ainvoke(sanitized, config, **kwargs)
        
        if isinstance(response, AIMessage) and isinstance(response.content, str):
            safe, _ = PolicyGuard.filter_output(response.content)
            response.content = safe
        return response

def build_llms(settings: Settings) -> LLMs:
    """Construct and return the configured LLM set."""
    logger.debug(f"Initializing LLMs. T0: {settings.utility_model}, T1: {settings.model}, T2: {settings.strong_model}")
    
    callbacks = [LLMMonitorCallback()]
    
    def create_guarded_llm(model, temp):
        base = ChatOpenAI(
            api_key=settings.openai_api_key,
            model=model,
            temperature=temp,
            max_retries=1,
            callbacks=callbacks
        )
        return GuardedChatOpenAI(base)
    
    # T0: Utility / Fast
    t0 = create_guarded_llm(settings.utility_model, 0.0)
    
    # T1: Standard / Chat
    t1 = create_guarded_llm(settings.model, settings.chat_temperature)
    
    # T2: High / Reasoning (Strong Model)
    t2 = create_guarded_llm(settings.strong_model, 0.7)
    
    return LLMs(t0=t0, t1=t1, t2=t2)

class ModelRouter:
    """
    Stateful router for resolving Call ID -> Model Instance.
    Handles Budgeting and Fallbacks.
    """
    def __init__(self, llms: LLMs):
        self.llms = llms
        self.strong_calls_this_turn = 0
        self.strong_tokens_this_turn = 0
        
    def reset_turn(self):
        self.strong_calls_this_turn = 0
        self.strong_tokens_this_turn = 0
        
    def select_model(self, call_id: str, packet: Dict[str, Any] = None) -> Any:
        """
        Select best model based on Policy & Budget.
        """
        tier = ModelPolicy.get_tier(call_id)
        
        # Budget Enforcer for T2
        if tier == LLMTier.T2:
            safe = ModelPolicy.check_strong_budget(self.strong_calls_this_turn, self.strong_tokens_this_turn)
            if not safe:
                logger.warning(f"Budget Exceeded for Strong Model ({call_id}). Downgrading to T1.")
                tier = LLMTier.T1
            else:
                self.strong_calls_this_turn += 1
                # Token counting is approx here, real counting happens in monitor
                # We assume 1k tokens per call for budget estimation
                self.strong_tokens_this_turn += 1000
        
        # Escalation Logic (Risky Content)
        if packet:
            risky_keywords = ["legal", "medical", "financial", "advice", "contract"]
            user_msg = str(packet.get("user_message", "")).lower()
            if any(k in user_msg for k in risky_keywords):
                if tier == LLMTier.T0: tier = LLMTier.T1
                elif tier == LLMTier.T1: tier = LLMTier.T2
        
        if tier == LLMTier.T2: return self.llms.t2
        if tier == LLMTier.T0: return self.llms.t0
        return self.llms.t1

# Legacy global accessor - to be deprecated or wrapped
def select_model(node_name: str, packet: Dict[str, Any], llms: LLMs) -> Any:
    """Deprecating: Use ModelRouter instead."""
    # Quick shim for existing calls if any
    router = ModelRouter(llms)
    return router.select_model(node_name, packet)

