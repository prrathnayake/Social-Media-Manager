from abc import ABC, abstractmethod
from typing import List, Dict, Any
import requests
import json
from app.config import settings
from app.logger import get_logger

logger = get_logger()

class SearchProvider(ABC):
    """Abstract base class for search providers."""
    
    @abstractmethod
    async def search(self, query: str, max_results: int = 3) -> List[Dict[str, str]]:
        """
        Execute search.
        Returns: List of dicts with 'content' and 'url'.
        """
        pass

class TavilyProvider(SearchProvider):
    async def search(self, query: str, max_results: int = 3) -> List[Dict[str, str]]:
        if not settings.tavily_api_key:
            raise ValueError("TAVILY_API_KEY not configured")
            
        from langchain_community.tools.tavily_search import TavilySearchResults
        from app.utils.resilience import async_retry_external
        
        tool = TavilySearchResults(
            max_results=max_results,
            tavily_api_key=settings.tavily_api_key
        )
        
        async for attempt in async_retry_external:
            with attempt:
                raw_res = await tool.ainvoke({"query": query})
        
        # Handle string return (error or raw json)
        if isinstance(raw_res, str):
            try:
                raw_res = json.loads(raw_res)
            except:
                # If pure error string
                logger.warning(f"Tavily returned string: {raw_res}")
                return [{"content": raw_res, "url": "error"}]
                
        results = []
        if isinstance(raw_res, list):
            for r in raw_res:
                results.append({
                    "content": r.get("content", ""),
                    "url": r.get("url", "")
                })
        return results

class SerpAPIProvider(SearchProvider):
    async def search(self, query: str, max_results: int = 3) -> List[Dict[str, str]]:
        if not settings.serpapi_api_key:
            raise ValueError("SERPAPI_API_KEY not configured")
            
        params = {
            "q": query,
            "api_key": settings.serpapi_api_key,
            "num": max_results,
            "engine": "google"
        }
        
        try:
             from app.utils.resilience import async_retry_external
             async for attempt in async_retry_external:
                with attempt:
                    # We use direct requests to avoid extra dependencies if possible, 
                    # or langchain_community.utilities.SerpAPIWrapper if preferred.
                    # Direct is lightweight.
                    resp = requests.get("https://serpapi.com/search", params=params)
                    resp.raise_for_status()
                    data = resp.json()
            
             results = []
             # Organic results
             organic = data.get("organic_results", [])
             for res in organic:
                snippet = res.get("snippet", res.get("title", ""))
                link = res.get("link", "")
                results.append({"content": snippet, "url": link})
                
             return results[:max_results]
        except Exception as e:
            logger.error(f"SerpAPI failed after retries: {e}")
            raise e

class OpenAIDeepResearchProvider(SearchProvider):
    async def search(self, query: str, max_results: int = 3) -> List[Dict[str, str]]:
        # This is a bit distinct: it generates content rather than finding links.
        # But to fit the interface, we return generated answers as 'content'.
        
        from app.llm_controller import run_llm
        from langchain_core.messages import SystemMessage, HumanMessage
        
        prompt = f"""
        You are simulating a Deep Research engine.
        User query: {query}
        
        Provide a detailed, fact-checked summary as if you searched the web.
        Cite 'Internal Knowledge' as source.
        """
        
        resp_msg, _ = await run_llm(
            call_id="tools.deep_research", # Ensure this exists in registry or uses fallback
            variables={"query": query},
            messages=[HumanMessage(content=prompt)]
        )
        
        return [{
            "content": resp_msg.content,
            "url": "internal://openai-deep-research"
        }]

def get_search_provider() -> SearchProvider:
    provider_name = settings.search_provider
    
    if provider_name == "serpapi":
        return SerpAPIProvider()
    elif provider_name == "openai":
        return OpenAIDeepResearchProvider()
    else:
        return TavilyProvider()
