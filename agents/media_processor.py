"""
Media Processing Agent
Integrates Nano Banana Pro for image/video generation.
"""
from typing import Dict, Any
from app.tools.nano_banana import generate_image
from app.logger import get_logger

logger = get_logger()

class MediaProcessor:
    def __init__(self):
        pass

    def generate_media(self, prompt: str, media_type: str = "image", aspect_ratio: str = "1:1") -> str:
        """
        Generates media based on a prompt.
        """
        logger.info(f"Processing media request: {media_type} - {prompt} ({aspect_ratio})")
        
        if media_type.lower() == "image":
            # Call Nano Banana tool
            try:
                result_url = generate_image(prompt, aspect_ratio=aspect_ratio)
                logger.info(f"Media generated: {result_url}")
                return result_url
            except Exception as e:
                logger.error(f"Error generating image: {e}")
                return "Error generating image"
        
        return f"Unsupported media type: {media_type}"
