"""
E2E Tests for Remotion Video Generation.
"""
import os
import unittest
import shutil
from app.tools.video import generate_video
from agents.media_processor import MediaProcessor

class TestRemotionE2E(unittest.TestCase):
    """
    End-to-End tests for video generation.
    WARNING: These tests actually run the Remotion CLI and generate video files.
    They may be slow (10-30s).
    """

    def setUp(self):
        # Ensure we are in the project root context if needed
        self.output_dir = os.path.join(os.getcwd(), "data", "generated_videos")
        os.makedirs(self.output_dir, exist_ok=True)

    def test_01_tool_direct_execution(self):
        """Test calling the underlying video generation tool directly."""
        print("\nRunning direct tool execution test...")
        
        props = {
            "title": "E2E Test",
            "subtitle": "Direct Tool Execution",
            "color": "#00ff00"
        }
        filename = "e2e_direct_test.mp4"
        
        path = generate_video(
            composition_id="HelloWorld",
            props=props,
            output_filename=filename
        )
        
        # Verify file exists
        self.assertTrue(os.path.exists(path), f"Video file not found at {path}")
        self.assertTrue(path.endswith(filename))
        
        # Check file size to ensure it's not empty
        size = os.path.getsize(path)
        self.assertGreater(size, 1024, "Video file seems too small (<1KB)")
        print(f"Generated video: {path} ({size} bytes)")

    def test_02_media_processor_integration(self):
        """Test generating video via the MediaProcessor agent."""
        print("\nRunning MediaProcessor integration test...")
        
        processor = MediaProcessor()
        
        prompt = "E2E Integration Test Title that is long enough" + ("-" * 20) + "Subtitle part"
        
        # This should trigger the mapping logic in MediaProcessor
        result_path = processor.generate_media(
            prompt=prompt,
            media_type="video",
            aspect_ratio="16:9"
        )
        
        # Verify result
        self.assertTrue(os.path.isabs(result_path), "Result path should be absolute")
        self.assertTrue(os.path.exists(result_path), f"Video file not found at {result_path}")
        self.assertIn("mp4", result_path)
        
        print(f"Agent generated video: {result_path}")

if __name__ == "__main__":
    unittest.main()
