from dataclasses import dataclass
from enum import Enum
from typing import Dict, Any, Optional
from langchain_openai import ChatOpenAI
from app.config import Settings
from app.logger import get_logger

logger = get_logger()

class LLMTier(Enum):
    T0 = "t0" # Fast/Cheap (Routing, JSON control)
    T1 = "t1" # Mid (Synthesis, Planning)
    T2 = "t2" # High (Reasoning, Creative)

@dataclass(frozen=True)
class LLMs:
    """
    Immutable container for the various LLM tiers.
    
    Attributes:
        t0: Fast/Cheap model (e.g. gpt-4o-mini).
        t1: Mid-range model (e.g. gpt-4o).
        t2: High-end model (e.g. gpt-4o / o1).
        
        Legacy aliases for backward compatibility:
        utility -> t0
        chat -> t1
    """
    t0: Any # ChatOpenAI or GuardedChatOpenAI
    t1: Any
    t2: Any
    
    @property
    def utility(self) -> ChatOpenAI:
        return self.t0
        
    @property
    def chat(self) -> ChatOpenAI:
        return self.t1

from app.llm_monitor import LLMMonitorCallback
from app.policy.guard import PolicyGuard
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, AIMessage

class GuardedChatOpenAI:
    """Wrapper that enforces PolicyGuard on input/output."""
    def __init__(self, llm: ChatOpenAI):
        self.llm = llm

    def invoke(self, input: Any, config: Optional[Dict] = None, **kwargs: Any) -> Any:
        # 1. Sanitize Input
        messages = input if isinstance(input, list) else [HumanMessage(content=str(input))]
        sanitized_messages = []
        for m in messages:
            if isinstance(m.content, str):
                safe_text, report = PolicyGuard.sanitize(m.content)
                sanitized_messages.append(type(m)(content=safe_text))
            else:
                sanitized_messages.append(m)
                
        # 2. Invoke Real LLM
        response = self.llm.invoke(sanitized_messages, config, **kwargs)
        
        # 3. Filter Output
        if isinstance(response, AIMessage) and isinstance(response.content, str):
            safe_content, blocked = PolicyGuard.filter_output(response.content)
            response.content = safe_content
            
        return response

    async def ainvoke(self, input: Any, config: Optional[Dict] = None, **kwargs: Any) -> Any:
        # 1. Sanitize Input
        messages = input if isinstance(input, list) else [HumanMessage(content=str(input))]
        sanitized_messages = []
        for m in messages:
            if isinstance(m.content, str):
                safe_text, report = PolicyGuard.sanitize(m.content)
                sanitized_messages.append(type(m)(content=safe_text))
            else:
                sanitized_messages.append(m)
                
        # 2. Invoke Real LLM (Async)
        response = await self.llm.ainvoke(sanitized_messages, config, **kwargs)
        
        # 3. Filter Output
        if isinstance(response, AIMessage) and isinstance(response.content, str):
            safe_content, blocked = PolicyGuard.filter_output(response.content)
            response.content = safe_content
            
        return response
        
    def bind_tools(self, tools: list) -> 'GuardedChatOpenAI':
        """Enable tool binding by delegating to internal LLM, then re-wrapping."""
        # bind_tools returns a Runnable, not strict ChatOpenAI. 
        # We need to wrap that runnable too?
        # Or we rely on the fact that bind_tools returns a `RunnableBinding`.
        # We can just return a wrapped runnable.
        bound = self.llm.bind_tools(tools)
        return GuardedRunnable(bound)

class GuardedRunnable:
    """Wrapper for RunnableBinding result of bind_tools."""
    def __init__(self, runnable):
        self.runnable = runnable
        
    def invoke(self, input: Any, config: Optional[Dict] = None, **kwargs: Any) -> Any:
        messages = input if isinstance(input, list) else [HumanMessage(content=str(input))]
        sanitized_messages = []
        for m in messages:
            if isinstance(m.content, str):
                safe_text, report = PolicyGuard.sanitize(m.content)
                sanitized_messages.append(type(m)(content=safe_text))
            else:
                sanitized_messages.append(m)
                
        response = self.runnable.invoke(sanitized_messages, config, **kwargs)
        
        if isinstance(response, AIMessage) and isinstance(response.content, str):
            safe_content, blocked = PolicyGuard.filter_output(response.content)
            response.content = safe_content
            
        return response

    async def ainvoke(self, input: Any, config: Optional[Dict] = None, **kwargs: Any) -> Any:
        messages = input if isinstance(input, list) else [HumanMessage(content=str(input))]
        sanitized_messages = []
        for m in messages:
            if isinstance(m.content, str):
                safe_text, report = PolicyGuard.sanitize(m.content)
                sanitized_messages.append(type(m)(content=safe_text))
            else:
                sanitized_messages.append(m)
                
        response = await self.runnable.ainvoke(sanitized_messages, config, **kwargs)
        
        if isinstance(response, AIMessage) and isinstance(response.content, str):
            safe_content, blocked = PolicyGuard.filter_output(response.content)
            response.content = safe_content
            
        return response

def build_llms(settings: Settings) -> LLMs:
    """
    Construct and return the configured LLM set.
    """
    logger.debug(f"Initializing LLMs. Main: {settings.model}, Utility: {settings.utility_model}")
    
    callbacks = [LLMMonitorCallback()]
    
    # helper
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
    
    # T2: High / Reasoning
    t2 = create_guarded_llm(settings.model, 0.7)
    
    return LLMs(t0=t0, t1=t1, t2=t2)

def select_model(node_name: str, packet: Dict[str, Any], llms: LLMs) -> ChatOpenAI:
    """
    Select the appropriate model tier based on node and context risk.
    """
    tier = LLMTier.T0
    
    # Base Mapping
    if node_name == "control_decision":
        tier = LLMTier.T0
    elif node_name == "research_gate":
        tier = LLMTier.T0
    elif node_name == "synthesize":
        tier = LLMTier.T1
    elif node_name == "qa_gate":
        tier = LLMTier.T0 
    elif node_name == "build_prompt":
        tier = LLMTier.T2
    elif node_name == "generate":
        tier = LLMTier.T1
    elif node_name == "run_tools":
        tier = LLMTier.T1 
    elif node_name == "agent.system":
        tier = LLMTier.T1
    elif node_name == "rate_memory":
        tier = LLMTier.T0
        
    # Escalation Policy matches
    # user asks for legal/medical/finance claims (keyword check)
    risky_keywords = ["legal", "medical", "financial", "advice", "contract", "diagnosis"]
    user_msg = str(packet.get("user_message", "")).lower()
    is_risky = any(k in user_msg for k in risky_keywords)
    
    # Controller validator failed previously?
    # Context usually doesn't have history of validation failures passed in explicitly in simple packet
    # unless we check 'last_controller_decision' metadata if present in packet.
    
    if is_risky:
        if tier == LLMTier.T0: tier = LLMTier.T1
        elif tier == LLMTier.T1: tier = LLMTier.T2
        
    # Return instance
    if tier == LLMTier.T2: return llms.t2
    if tier == LLMTier.T1: return llms.t1
    return llms.t0
