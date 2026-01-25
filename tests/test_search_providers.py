import unittest
from unittest.mock import MagicMock, patch
from app.tools.search_providers import TavilyProvider, SerpAPIProvider, OpenAIDeepResearchProvider, get_search_provider
from app.config import settings

class TestSearchProviders(unittest.TestCase):
    
    def test_factory_returns_correct_provider(self):
        # 1. Default (Tavily)
        with patch('app.config.settings.search_provider', 'tavily'):
            p = get_search_provider()
            self.assertIsInstance(p, TavilyProvider)
            
        # 2. SerpAPI
        with patch('app.config.settings.search_provider', 'serpapi'):
            p = get_search_provider()
            self.assertIsInstance(p, SerpAPIProvider)
            
        # 3. OpenAI
        with patch('app.config.settings.search_provider', 'openai'):
            p = get_search_provider()
            self.assertIsInstance(p, OpenAIDeepResearchProvider)

    @patch('app.tools.search_providers.requests.get')
    def test_serpapi_provider(self, mock_get):
        # Mock Response
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "organic_results": [
                {"title": "Result 1", "link": "http://example.com/1", "snippet": "Snippet 1"},
                {"title": "Result 2", "link": "http://example.com/2", "snippet": "Snippet 2"}
            ]
        }
        mock_get.return_value = mock_resp
        
        with patch('app.config.settings.serpapi_api_key', 'test_key'):
            provider = SerpAPIProvider()
            results = provider.search("test query", max_results=2)
            
            self.assertEqual(len(results), 2)
            self.assertEqual(results[0]["content"], "Snippet 1")
            self.assertEqual(results[0]["url"], "http://example.com/1")
            
            # Verify API call params
            args, kwargs = mock_get.call_args
            self.assertIn("api_key", kwargs['params'])
            self.assertEqual(kwargs['params']['q'], "test query")

    @patch('langchain_openai.ChatOpenAI')
    @patch('app.tools.search_providers.settings')
    def test_openai_provider(self, mock_settings, MockChat):
        # Mock LLM
        mock_llm = MockChat.return_value
        mock_llm.invoke.return_value = MagicMock(content="Deep research summary here.")
        
        provider = OpenAIDeepResearchProvider()
        results = provider.search("complex query")
        
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["content"], "Deep research summary here.")
        self.assertEqual(results[0]["url"], "internal://openai-deep-research")

if __name__ == '__main__':
    unittest.main()
