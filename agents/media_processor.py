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
        
        elif media_type.lower() == "video":
            # Call Remotion tool
            from app.tools.video import generate_video
            try:
                # Map prompt to props implicitly for now
                # In a real scenario, we'd want more structured props from the LLM
                props = {
                    "title": prompt[:30], # extract title
                    "subtitle": prompt[30:100], # extract subtitle
                    "color": "#ff0000" # default
                }
                result_path = generate_video(props=props)
                return result_path
            except Exception as e:
                logger.error(f"Error generating video: {e}")
                return f"Error generating video: {e}"

        return f"Unsupported media type: {media_type}"
