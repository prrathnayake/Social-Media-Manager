import logging
from tenacity import (
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    AsyncRetrying
)
import openai
from httpx import NetworkError, TimeoutException

logger = logging.getLogger(__name__)

# Transient errors that warrant a retry
# We include specific OpenAI errors and generic network errors
TRANSIENT_ERRORS = (
    openai.RateLimitError,
    openai.APIConnectionError,
    openai.Timeout,
    openai.InternalServerError,
    NetworkError, 
    TimeoutException,
    ConnectionError,
    TimeoutError
)

def log_retry_attempt(retry_state):
    """Log retry attempts with details."""
    logger.warning(
        f"Retrying call (attempt {retry_state.attempt_number}) due to: {retry_state.outcome.exception()}"
    )

# 1. LLM Retry Policy (Async)
# - Wait: 1s, 2s, 4s, 8s, 16s... (Exponential)
# - Max Attempts: 5
# - Robustness for Rate Limits and Flaky Connections
async_retry_llm = AsyncRetrying(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=1, max=60), # Wait up to 60s for rate limits
    retry=retry_if_exception_type(TRANSIENT_ERRORS),
    before_sleep=log_retry_attempt,
    reraise=True
)

# 2. External API Retry Policy (Search, Tools)
# - Less aggressive max wait, standard backoff
async_retry_external = AsyncRetrying(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type((NetworkError, TimeoutException, ConnectionError, TimeoutError)),
    before_sleep=log_retry_attempt,
    reraise=True
)

async def safe_llm_invoke(executable, messages, **kwargs):
    """
    Execute an LLM chain/runnable with robust retry logic.
    Wrapper around `executable.ainvoke(messages)`.
    """
    async for attempt in async_retry_llm:
        with attempt:
            return await executable.ainvoke(messages, **kwargs)

from langchain_core.embeddings import Embeddings as BaseEmbeddings
from typing import List

class ResilientEmbeddings(BaseEmbeddings):
    """
    Wrapper for Embeddings models that adds retry logic to embedding generation.
    Inherits from LangChain's Embeddings base class for full FAISS compatibility.
    """
    def __init__(self, base_embeddings):
        self.base_embeddings = base_embeddings

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Embed a list of documents with retry logic."""
        from tenacity import Retrying
        sync_retry = Retrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=2, max=10),
            retry=retry_if_exception_type(TRANSIENT_ERRORS),
            before_sleep=log_retry_attempt,
            reraise=True
        )
        
        for attempt in sync_retry:
            with attempt:
                return self.base_embeddings.embed_documents(texts)

    def embed_query(self, text: str) -> List[float]:
        """Embed a single query with retry logic."""
        from tenacity import Retrying
        sync_retry = Retrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=2, max=10),
            retry=retry_if_exception_type(TRANSIENT_ERRORS),
            before_sleep=log_retry_attempt,
            reraise=True
        )
        
        for attempt in sync_retry:
            with attempt:
                return self.base_embeddings.embed_query(text)
                
    # Async methods for potential async usage
    async def aembed_documents(self, texts: List[str]) -> List[List[float]]:
         async for attempt in async_retry_external:
            with attempt:
                return await self.base_embeddings.aembed_documents(texts)

    async def aembed_query(self, text: str) -> List[float]:
         async for attempt in async_retry_external:
            with attempt:
                return await self.base_embeddings.aembed_query(text)
