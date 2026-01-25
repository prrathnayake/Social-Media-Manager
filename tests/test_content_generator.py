"""
Unit tests for ContentGenerator
"""
import pytest
import shutil
import tempfile
from unittest.mock import MagicMock, AsyncMock
from agents.content_generator import ContentGenerator
from memory.preferences import PreferencesManager

@pytest.mark.asyncio
class TestContentGenerator:
    @pytest.fixture(autouse=True)
    def setup(self):
        # Create a temp directory for preferences
        self.test_dir = tempfile.mkdtemp()
        self.prefs = PreferencesManager(self.test_dir)
        
        # Setup dummy templates and preferences
        # save_templates now writes individual files to templates/ dir
        self.prefs.save_templates({
            "twitter_post": "TEST TWEET: {topic} {hashtags} context:{extra}"
        })
        self.prefs.save_preferences({
            "hashtags": "#UnitTest",
            "tone": "robotic"
        })
        self.prefs.save_context({
            "extra": "FromContext"
        })
        
        self.generator = ContentGenerator(self.prefs)
        yield
        shutil.rmtree(self.test_dir)

    async def test_prompt_construction(self):
        """
        Test that the prompt is constructed correctly using templates, prefs, and context.
        """
    async def test_prompt_construction(self):
        """
        Test that the prompt is constructed correctly using templates, prefs, and context.
        """
        from unittest.mock import patch
        
        # Patch run_llm in the agents module
        mock_response = MagicMock()
        mock_response.content = "Generated Content"
        
        with patch("agents.content_generator.run_llm", new_callable=AsyncMock) as mock_run_llm:
            mock_run_llm.return_value = (mock_response, {})
            
            result = await self.generator.generate_content("AI", "Twitter")
            
            assert result == "Generated Content"
            
            # Verify call arguments
            # run_llm is called with call_id, variables, messages
            call_args = mock_run_llm.call_args
            kwargs = call_args.kwargs
            variables = kwargs.get('variables', {})
            
            # The prompt is inside variables['prompt'] (based on code reading)
            user_prompt = variables.get('prompt', '')
            
            print(f"Debug: Constructed Prompt: {user_prompt}")
            
            assert "TEST TWEET" in user_prompt
            assert "AI" in user_prompt
            assert "#UnitTest" in user_prompt
            assert "FromContext" in user_prompt
