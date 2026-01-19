"""
Test Image Generation State Machine
Covers: 
1. Strict validation in generate_media_asset
2. ImageBrief completeness logic
3. Prompt injection for GATHERING vs READY states
"""
import unittest
from unittest.mock import MagicMock, patch
from app.agent_tools import generate_media_asset, ImageBrief
from app.prompt_builder import build_messages

class TestImageStateMachine(unittest.TestCase):
    
    def setUp(self):
        # Patch settings for any implicit dependency
        self.settings_patcher = patch('app.config.settings')
        self.mock_settings = self.settings_patcher.start()
        self.mock_settings.kie_api_key = "test-key"
        self.mock_settings.data_dir = "tmp/data"
        self.mock_settings.assets_dir = "tmp/assets"
    
    def tearDown(self):
        self.settings_patcher.stop()

    def test_strict_tool_validation(self):
        """Test that generate_media_asset rejects incomplete inputs"""
        # Missing style
        result = generate_media_asset.func(
            subject="A cat",
            action="sitting",
            scene="on a mat",
            style="", # Missing
            aspect_ratio="1:1"
        )
        self.assertIn("TRANSITION DENIED", result)
        self.assertIn("style", result)
        
        # All valid
        with patch('agents.media_processor.MediaProcessor.generate_media') as mock_gen:
            mock_gen.return_value = "image.png"
            result = generate_media_asset.func(
                subject="A cat",
                action="sitting",
                scene="on a mat",
                style="oil painting",
                aspect_ratio="1:1"
            )
            self.assertEqual(result, "image.png")

    def test_brief_completeness(self):
        """Test ImageBrief calculation"""
        # Incomplete
        brief = ImageBrief(subject="Cat")
        self.assertFalse(brief.is_complete())
        self.assertIn("action", brief.missing_fields())
        
        # Complete
        brief = ImageBrief(
            subject="Cat", 
            action="Jump", 
            scene="Roof", 
            style="Cyberpunk"
        )
        self.assertTrue(brief.is_complete())

    def test_prompt_injection_gathering(self):
        """Test GATHERING state injection"""
        msgs = build_messages(
            user_input="Make an image",
            recent_messages=[],
            image_brief={"subject": "Cat"}, # Incomplete
            prompt_state="GATHERING"
        )
        
        system_content = msgs[-2].content # System prompt is usually second to last or earlier
        # Combine all system messages to check
        full_system = "\n".join([m.content for m in msgs if m.type == "system"])
        
        self.assertIn("STATE: GATHERING (STRICT)", full_system)
        self.assertIn("NOT colored authorized", full_system)

    def test_prompt_injection_ready(self):
        """Test READY state injection"""
        msgs = build_messages(
            user_input="Make an image",
            recent_messages=[],
            image_brief={"subject": "Cat", "action": "X", "scene": "Y", "style": "Z"},
            prompt_state="READY"
        )
        
        full_system = "\n".join([m.content for m in msgs if m.type == "system"])
        
        self.assertIn("STATE: READY", full_system)
        self.assertIn("authorized to call", full_system)

if __name__ == '__main__':
    unittest.main()
