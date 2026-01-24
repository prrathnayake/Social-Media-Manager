"""
Unit tests for ContentGenerator
"""
import unittest
import os
import shutil
import tempfile
from agents.content_generator import ContentGenerator
from memory.preferences import PreferencesManager

class TestContentGenerator(unittest.TestCase):
    def setUp(self):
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

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_prompt_construction(self):
        """
        Test that the prompt is constructed correctly using templates, prefs, and context.
        """
        # In a real unit test, mock self.generator.llm.invoke
        from unittest.mock import MagicMock
        
        # We need to set the mock on the instance's llm attribute (internally _llm)
        self.generator._llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "Generated Content"
        self.generator.llm.invoke.return_value = mock_response
        
        result = self.generator.generate_content("AI", "Twitter")
        
        self.assertEqual(result, "Generated Content")
        
        # Verify call arguments
        # args[0] is the list of messages
        call_args = self.generator._llm.invoke.call_args[0][0]
        user_msg = call_args[1].content
        
        print(f"Debug: Constructed Prompt: {user_msg}")
        
        self.assertIn("TEST TWEET", user_msg)
        self.assertIn("AI", user_msg)
        self.assertIn("#UnitTest", user_msg)
        self.assertIn("FromContext", user_msg)

if __name__ == '__main__':
    unittest.main()
