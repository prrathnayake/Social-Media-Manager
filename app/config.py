"""
Configuration module for the CLI agent.
Loads settings from environment variables with sensible defaults.
"""
from pydantic import BaseModel
from dotenv import load_dotenv
import os
from app.logger import get_logger

# Initialize logger
logger = get_logger()

# Load environment variables from .env file
load_dotenv()
logger.debug("Loaded environment variables from .env file")


class Settings(BaseModel):
    """
    Application settings loaded from environment variables.
    
    Attributes:
        openai_api_key: OpenAI API key for LLM and embeddings
        model: OpenAI model to use (default: gpt-4o-mini)
        data_dir: Directory where project data is stored
        recent_turns: Number of recent messages to include in context
        summary_trigger_chars: Character count threshold for triggering summary generation
    """
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    kie_api_key: str = os.getenv("KIE_API_KEY", "")
    kie_api_key: str = os.getenv("KIE_API_KEY", "")
    tavily_api_key: str = os.getenv("TAVILY_API_KEY", "")
    serpapi_api_key: str = os.getenv("SERPAPI_API_KEY", "")
    search_provider: str = os.getenv("SEARCH_PROVIDER", "tavily").lower()
    encryption_key: str = os.getenv("ENCRYPTION_KEY", "")
    model: str = os.getenv("OPENAI_MODEL", "gpt-4o")
    utility_model: str = os.getenv("OPENAI_UTILITY_MODEL", "gpt-4o-mini")
    embedding_model: str = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
    chat_temperature: float = float(os.getenv("CHAT_TEMPERATURE", "0.4"))
    utility_temperature: float = float(os.getenv("UTILITY_TEMPERATURE", "0"))
    data_dir: str = os.getenv("DATA_DIR", "data/projects")
    knowledge_dir: str = os.getenv("KNOWLEDGE_DIR", "knowledge")
    assets_dir: str = os.getenv("ASSETS_DIR", "data/assets")
    recent_turns: int = int(os.getenv("RECENT_TURNS", "12"))
    summary_trigger_chars: int = int(os.getenv("SUMMARY_TRIGGER_CHARS", "12000"))
    llm_mock_mode: bool = os.getenv("LLM_MOCK_MODE", "false").lower() == "true"
    log_llm_payloads: bool = os.getenv("LOG_LLM_PAYLOADS", "false").lower() == "true"
    log_to_console: bool = os.getenv("LOG_TO_CONSOLE", "false").lower() == "true"
    cli_verbose: bool = os.getenv("CLI_VERBOSE", "false").lower() == "true"
    cli_show_events: bool = os.getenv("CLI_SHOW_EVENTS", "false").lower() == "true"
    cli_loading_animation: bool = os.getenv("CLI_LOADING_ANIMATION", "true").lower() == "true"
    
    # Model Tier Configuration
    strong_model: str = os.getenv("OPENAI_STRONG_MODEL", "gpt-4o") # T2: Strategy/Reasoning
    
    # Budgets & Limits
    max_strong_calls_per_turn: int = int(os.getenv("MAX_STRONG_CALLS", "1"))
    max_strong_tokens_per_turn: int = int(os.getenv("MAX_STRONG_TOKENS", "10000"))
    enable_t0_cache: bool = os.getenv("ENABLE_T0_CACHE", "true").lower() == "true"
    
    # Tool settings
    max_tool_loops: int = int(os.getenv("MAX_TOOL_LOOPS", "2"))
    privacy_mode: bool = os.getenv("PRIVACY_MODE", "true").lower() == "true"
    
    # RAG settings
    rag_chunk_size: int = int(os.getenv("RAG_CHUNK_SIZE", "1000"))
    rag_chunk_overlap: int = int(os.getenv("RAG_CHUNK_OVERLAP", "200"))
    
    
    # Prompts - loaded from external files at runtime
    @property
    def system_prompt(self) -> str:
        from app.prompts import get_system_prompt
        return get_system_prompt()

    def __init__(self, **kwargs):
        """
        Initialize settings and log configuration.
        
        This method:
        1. Calls the parent BaseModel __init__ to validate and set fields
        2. Logs the initialized settings for debugging
        3. Checks if OpenAI API key is present and warns if missing
        
        The settings are loaded from environment variables via os.getenv(),
        with fallback defaults defined in the class attributes. This allows
        the application to work without a .env file, but will fail at runtime
        if OPENAI_API_KEY is not provided.
        
        Args:
            **kwargs: Any keyword arguments passed to BaseModel (typically none)
            
        Side Effects:
            - Logs initialization status
            - Logs warning if API key is missing
        """
        super().__init__(**kwargs)
        logger.info(f"Settings initialized: model={self.model}, utility={self.utility_model}, data_dir={self.data_dir}")
        logger.debug(f"Settings: embedding={self.embedding_model}, chat_temp={self.chat_temperature}, utility_temp={self.utility_temperature}")
        if not self.openai_api_key:
            logger.warning("OPENAI_API_KEY not set - agent will not function without it")


# Global settings instance
settings = Settings()
logger.debug("Settings instance created")
