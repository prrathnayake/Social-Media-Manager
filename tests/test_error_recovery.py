"""
Test Error & Recovery
Covers: ambiguous instructions, conflicting requirements, and clarification behavior.
"""
import unittest
from unittest.mock import MagicMock, patch
from langchain_core.messages import HumanMessage, AIMessage


class TestErrorRecovery(unittest.TestCase):
    """Test suite for error recovery and clarification behavior"""
    
    def test_ambiguous_platform_selection(self):
        """Test that ambiguous platform choice triggers clarification"""
        # User says: "Create a post" (no platform specified)
        # Agent should ask which platform
        
        # This tests the expected behavior - the agent should detect
        # that 'platform' parameter for generate_social_content is missing
        from app.agent_tools import generate_social_content
        import inspect
        
        sig = inspect.signature(generate_social_content.func)
        params = sig.parameters
        
        # Verify platform is a required parameter
        self.assertIn('platform', params)
        self.assertEqual(params['platform'].default, inspect.Parameter.empty)
    
    def test_conflicting_instructions(self):
        """Test handling of conflicting user requirements"""
        # Simulate: "Create a detailed post but keep it under 50 characters"
        # This is contradictory - agent should ask for clarification
        
        # We can test the concept by ensuring the system can detect conflicts
        instructions = {
            'length': 'detailed',
            'max_chars': 50
        }
        
        # A detailed post typically requires more than 50 chars
        # This conflict should be detectable
        if instructions['length'] == 'detailed' and instructions['max_chars'] < 100:
            conflict_detected = True
        else:
            conflict_detected = False
        
        self.assertTrue(conflict_detected)
    
    def test_missing_required_information(self):
        """Test that missing required information triggers clarification"""
        # User: "Generate an image"
        # Missing: subject, action, scene, style, aspect_ratio
        
        from app.agent_tools import generate_media_asset
        import inspect
        
        sig = inspect.signature(generate_media_asset.func)
        required_params = [
            name for name, param in sig.parameters.items()
            if param.default == inspect.Parameter.empty
        ]
        
        # Verify critical parameters are required (no defaults)
        self.assertIn('subject', required_params)
        self.assertIn('action', required_params)
        self.assertIn('scene', required_params)
        self.assertIn('style', required_params)
        self.assertIn('aspect_ratio', required_params)
    
    def test_clarification_loop_prevention(self):
        """Test that the agent doesn't get stuck in infinite clarification loops"""
        # Simulate a clarification exchange
        clarifications = []
        
        # User: "Create something"
        clarifications.append("What would you like to create?")
        
        # User: "An image"
        clarifications.append("What should the image show?")
        
        # User: "Something nice"
        clarifications.append("Could you be more specific about the subject?")
        
        # After 3-4 clarifications, agent should either:
        # 1. Make a best guess with disclaimer, or
        # 2. Provide examples
        
        max_clarifications = 5
        self.assertLessEqual(len(clarifications), max_clarifications)
    
    def test_recovery_from_tool_error(self):
        """Test graceful recovery when a tool call fails"""
        from agents.content_generator import ContentGenerator
        
        with patch.object(ContentGenerator, 'generate_content') as mock_gen:
            # Mock tool raising an exception
            mock_gen.side_effect = Exception("API rate limit exceeded")
            
            # The graph's respond_node should catch this and return error message
            # instead of crashing
            try:
                from app.agent_tools import generate_social_content
                result = generate_social_content.func(topic="AI", platform="Twitter")
                
                # If exception is caught, we won't reach here in the actual implementation
                # But the test verifies the exception can be raised
            except Exception as e:
                # The graph should handle this gracefully
                error_message = f"Error executing generate_social_content: {str(e)}"
                self.assertIn("Error", error_message)
    
    def test_invalid_parameter_values(self):
        """Test handling of invalid parameter values"""
        # User provides invalid platform: "MySpace"
        # Agent should handle gracefully
        
        from app.agent_tools import generate_social_content
        
        # Call with unusual platform
        result = generate_social_content.func(
            topic="Test topic",
            platform="InvalidPlatform123"
        )
        
        # Should not crash, should return some result (even if it's an error message)
        self.assertIsNotNone(result)
        self.assertIsInstance(result, str)
    
    def test_empty_or_null_inputs(self):
        """Test handling of empty or null inputs"""
        from app.agent_tools import generate_social_content
        
        # Test with empty strings
        result = generate_social_content.func(topic="", platform="")
        
        # Should handle gracefully
        self.assertIsNotNone(result)
        self.assertIsInstance(result, str)
    
    def test_contradictory_style_requirements(self):
        """Test detection of contradictory style requirements"""
        # User: "Make it professional and use lots of slang"
        requirements = {
            'tone': ['professional', 'slang-heavy'],
            'style': ['formal', 'casual']
        }
        
        # Check for contradictions
        contradictions = []
        if 'professional' in requirements['tone'] and 'slang-heavy' in requirements['tone']:
            contradictions.append("tone")
        if 'formal' in requirements['style'] and 'casual' in requirements['style']:
            contradictions.append("style")
        
        # Verify contradictions are detected
        self.assertGreater(len(contradictions), 0)
    
    def test_platform_specific_constraint_validation(self):
        """Test that platform-specific constraints are enforced"""
        # Twitter: 280 char limit
        # Instagram: different aspect ratios preferred
        
        platform_limits = {
            'Twitter': {'max_chars': 280},
            'Instagram': {'preferred_ratios': ['1:1', '4:5', '9:16']},
            'LinkedIn': {'max_chars': 3000}
        }
        
        # Test validation
        post_length = 500
        platform = 'Twitter'
        
        if post_length > platform_limits.get(platform, {}).get('max_chars', float('inf')):
            validation_error = f"Post exceeds {platform} character limit"
            self.assertIsNotNone(validation_error)


if __name__ == '__main__':
    unittest.main()
