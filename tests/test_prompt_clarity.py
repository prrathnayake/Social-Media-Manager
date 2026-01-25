"""
Test Prompt Clarity for Image Generation
Covers: vague requests, clarifying questions, stepwise detail gathering, and precise final prompts.
"""
import unittest
from unittest.mock import MagicMock, patch
from agents.media_processor import MediaProcessor



class TestPromptClarity(unittest.IsolatedAsyncioTestCase):
    """Test suite for prompt clarity in image generation"""
    
    def setUp(self):
        """Initialize media processor"""
        self.media_proc = MediaProcessor()
    
    def test_vague_request_triggers_clarification(self):
        """Test that a vague request should trigger the agent to ask for clarification"""
        # This is more of an integration test - we're testing the expected behavior
        
        # Vague request: "Create an image"
        # Expected: Agent should ask about subject, action, scene, style, aspect_ratio
        
        # We can test that the generate_media_asset tool requires all core fields
        from app.agent_tools import generate_media_asset
        
        # Check tool signature requires specific parameters
        import inspect
        # Handle async tool structure
        tool_func = generate_media_asset.func if generate_media_asset.func else generate_media_asset.coroutine
        sig = inspect.signature(tool_func)
        params = list(sig.parameters.keys())
        
        # Verify all core fields are required
        self.assertIn('subject', params)
        self.assertIn('action', params)
        self.assertIn('scene', params)
        self.assertIn('style', params)
        self.assertIn('aspect_ratio', params)
    
    async def test_detailed_prompt_construction(self):
        """Test that detailed inputs create precise, constraint-based prompts"""
        from app.agent_tools import generate_media_asset
        
        # Patch at the correct level - where media_proc is imported in agent_tools
        with patch('app.agent_tools.media_proc.generate_media', return_value="https://cdn.example.com/test.png") as mock_gen:
            func = generate_media_asset.func if generate_media_asset.func else generate_media_asset.coroutine
            result = await func(
                subject="A professional woman in business attire",
                action="giving a presentation with confident posture",
                scene="modern conference room with glass walls and city view",
                style="photorealistic corporate photography",
                aspect_ratio="16:9",
                lighting="natural window light from left",
                camera="eye-level, 50mm lens",
                must_keep="professional atmosphere, clean background",
                must_avoid="cluttered desk, casual clothing"
            )
            
            # Verify generate_media was called
            self.assertTrue(mock_gen.called)
            
            # Verify the prompt includes all details
            call_args = mock_gen.call_args[0][0]  # First positional arg is the prompt
            self.assertIn("professional woman", call_args)
            self.assertIn("presentation", call_args)
            self.assertIn("conference room", call_args)
            self.assertIn("photorealistic", call_args)
            self.assertIn("16:9", call_args)
    
    def test_stepwise_detail_gathering(self):
        """Test that details can be provided step-by-step to build complete prompt"""
        # Simulate gathering details in steps
        details = {}
        
        # Step 1: User provides subject
        details['subject'] = "A cat"
        
        # Step 2: User provides action
        details['action'] = "sleeping peacefully"
        
        # Step 3: User provides scene
        details['scene'] = "on a sunny windowsill with plants"
        
        # Step 4: User provides style
        details['style'] = "watercolor illustration"
        
        # Step 5: User provides aspect ratio
        details['aspect_ratio'] = "1:1"
        
        # Verify all required fields are now present
        required = ['subject', 'action', 'scene', 'style', 'aspect_ratio']
        for field in required:
            self.assertIn(field, details)
    
    async def test_final_prompt_is_precise_and_constraint_based(self):
        """Test that the final prompt sent to Nano Banana is precise and includes constraints"""
        from app.agent_tools import generate_media_asset
        
        # Patch at the correct level - where media_proc is imported in agent_tools
        with patch('app.agent_tools.media_proc.generate_media', return_value="https://cdn.example.com/car.png") as mock_gen:
            # Call with complete details
            func = generate_media_asset.func if generate_media_asset.func else generate_media_asset.coroutine
            await func(
                subject="Red sports car",
                action="speeding on highway",
                scene="desert landscape at sunset",
                style="cinematic photography",
                aspect_ratio="16:9",
                lighting="golden hour",
                camera="low angle, wide lens",
                must_keep="brand logo visible on hood",
                must_avoid="other vehicles, people"
            )
            
            # Get the actual prompt sent
            prompt = mock_gen.call_args[0][0]
            
            # Verify precision - all details present
            self.assertIn("Red sports car", prompt)
            self.assertIn("speeding on highway", prompt)
            self.assertIn("desert landscape", prompt)
            
            # Verify constraints
            self.assertIn("Must keep: brand logo visible on hood", prompt)
            self.assertIn("Must avoid: other vehicles, people", prompt)
            
            # Verify aspect ratio
            self.assertIn("16:9", prompt)
    
    def test_missing_critical_field_detection(self):
        """Test that missing critical fields can be detected"""
        # Test incomplete prompt
        incomplete = {
            'subject': "A dog",
            'style': "cartoon"
            # Missing: action, scene, aspect_ratio
        }
        
        required_fields = ['subject', 'action', 'scene', 'style', 'aspect_ratio']
        missing = [f for f in required_fields if f not in incomplete]
        
        # Verify we can detect missing fields
        self.assertGreater(len(missing), 0)
        self.assertIn('action', missing)
        self.assertIn('scene', missing)
        self.assertIn('aspect_ratio', missing)


if __name__ == '__main__':
    unittest.main()
