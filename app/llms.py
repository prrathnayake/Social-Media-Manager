from dataclasses import dataclass
from langchain_openai import ChatOpenAI
from app.config import Settings
from app.logger import get_logger

logger = get_logger()

@dataclass(frozen=True)
class LLMs:
    """
    Immutable container for the various LLM instances used by the agent.
    
    Attributes:
        chat: Main model for user interactions and tool calling.
        utility: Cheaper/faster model for summaries, extraction, and background tasks.
    """
    chat: ChatOpenAI
    utility: ChatOpenAI
    
from app.llm_monitor import LLMMonitorCallback  # Import monitor

def build_llms(settings: Settings) -> LLMs:
    """
    Construct and return the configured LLM set.
    All ChatOpenAI instantiation should happen here.
    """
    logger.debug(f"Initializing LLMs. Chat: {settings.model} (t={settings.chat_temperature}), Utility: {settings.utility_model} (t={settings.utility_temperature})")
    
    # Initialize implementation callbacks
    callbacks = [LLMMonitorCallback()]
    
    # Main Chat Model
    # Uses max_retries=2 for "retry once" behavior (1 initial + 2 retries = 3 total, close enough to user req)
    # User said "retry once", standard is usually 3. I'll set max_retries=1 to match "retry once".
    chat = ChatOpenAI(
        api_key=settings.openai_api_key,
        model=settings.model,
        temperature=settings.chat_temperature,
        max_retries=1,
        callbacks=callbacks
    )
    
    # Utility Model
    # Often deterministic (temp=0)
    utility = ChatOpenAI(
        api_key=settings.openai_api_key,
        model=settings.utility_model,
        temperature=settings.utility_temperature,
        max_retries=1,
        callbacks=callbacks
    )
    
    return LLMs(chat=chat, utility=utility)
