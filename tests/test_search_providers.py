import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from app.tools.search_providers import TavilyProvider, SerpAPIProvider, OpenAIDeepResearchProvider, get_search_provider

# Use pytest-asyncio
pytestmark = pytest.mark.asyncio

class TestSearchProviders:
    
    async def test_factory_returns_correct_provider(self):
        # 1. Default (Tavily)
        with patch('app.config.settings.search_provider', 'tavily'):
            p = get_search_provider()
            assert isinstance(p, TavilyProvider)
            
        # 2. SerpAPI
        with patch('app.config.settings.search_provider', 'serpapi'):
            p = get_search_provider()
            assert isinstance(p, SerpAPIProvider)
            
        # 3. OpenAI
        with patch('app.config.settings.search_provider', 'openai'):
            p = get_search_provider()
            assert isinstance(p, OpenAIDeepResearchProvider)

    async def test_serpapi_provider(self):
        # Mock httpx AsyncClient response
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "organic_results": [
                {"title": "Result 1", "link": "http://example.com/1", "snippet": "Snippet 1"},
                {"title": "Result 2", "link": "http://example.com/2", "snippet": "Snippet 2"}
            ]
        }
        mock_response.raise_for_status = MagicMock()
        
        with patch('app.config.settings.serpapi_api_key', 'test_key'):
            with patch('httpx.AsyncClient') as mock_client:
                # Set up async context manager mock
                mock_instance = AsyncMock()
                mock_instance.get = AsyncMock(return_value=mock_response)
                mock_client.return_value.__aenter__.return_value = mock_instance
                
                provider = SerpAPIProvider()
                results = await provider.search("test query", max_results=2)
                
                assert len(results) == 2
                assert results[0]["content"] == "Snippet 1"
                assert results[0]["url"] == "http://example.com/1"

    @patch('app.llm_controller.run_llm')
    async def test_openai_provider(self, mock_run_llm):
        # Mock run_llm response
        mock_run_llm.return_value = (MagicMock(content="Deep research summary here."), {})
        
        provider = OpenAIDeepResearchProvider()
        
        # Ensure we await
        results = await provider.search("complex query")
        
        assert len(results) == 1
        assert results[0]["content"] == "Deep research summary here."
        assert results[0]["url"] == "internal://openai-deep-research"
