"""
Vision tools for image analysis.
"""
from typing import Optional
import os
import base64
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from app.config import settings

def encode_image(image_path: str) -> str:
    """Read and encode an image file to base64."""
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

@tool(description="Analyze an image file and answer questions about it. Provide the absolute file path.")
def analyze_image(file_path: str, query: str = "Describe this image in detail.") -> str:
    """
    Analyze an attached image file.
    
    Args:
        file_path: Absolute path to the image file OR a web URL (http/https).
        query: Specific question or instruction for analysis.
    """
    is_url = file_path.startswith("http://") or file_path.startswith("https://")
    final_path = file_path

    if not is_url:
        # Security: Prevent arbitrary file read
        from app.security import safe_join
        safe_path = None
        
        # Try primary data directory (projects)
        try:
            safe_path = safe_join(settings.data_dir, file_path)
        except ValueError:
            # Try assets directory (global assets)
            try:
                safe_path = safe_join(settings.assets_dir, file_path)
            except ValueError:
                return f"Security Error: Access denied to {file_path}. File must be in project data or assets."
        
        if not os.path.exists(safe_path):
             return f"Error: Image file not found at {safe_path}"
             
        final_path = safe_path

    try:
        # Prepare content based on type
        if is_url:
             image_content = {
                "type": "image_url",
                "image_url": {"url": final_path}
            }
        else:
            # 1. Encode image
            base64_image = encode_image(final_path)
            image_content = {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/jpeg;base64,{base64_image}"
                },
            }
        
        # 2. Invoke Vision Model (Must be GPT-4o or similar)
        # We use a dedicated instance to ensure vision capability regardless of main specific setting
        vision_llm = ChatOpenAI(
            api_key=settings.openai_api_key,
            model="gpt-4o", 
            temperature=0.2,
            max_tokens=500
        )
        
        message = HumanMessage(
            content=[
                {"type": "text", "text": query},
                image_content,
            ]
        )
        
        response = vision_llm.invoke([message])
        return response.content
        
    except Exception as e:
        return f"Error analyzing image: {str(e)}"
