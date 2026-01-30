from enum import Enum
from typing import Dict, Any, Optional
import json
from langchain_core.messages import SystemMessage
from langchain_openai import ChatOpenAI
from app.prompt_compiler import builder
from app.logger import get_logger
from app.llm_controller import run_llm
from app.llms import LLMs

logger = get_logger()

class Scope(Enum):
    SOCIAL_MEDIA_RELATED = "SOCIAL_MEDIA_RELATED"
    AMBIGUOUS = "AMBIGUOUS"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"

class Intent(Enum):
    CHAT = "CHAT"
    CONTENT_GENERATION = "CONTENT_GENERATION"
    IMAGE_GENERATION = "IMAGE_GENERATION"
    UTILITY_FILE_OP = "UTILITY_FILE_OP"  # File utilities (always allowed in project context)
    RESEARCH = "RESEARCH"
    UNKNOWN = "UNKNOWN"

# Keywords that indicate image generation intent (should NOT be blocked)
IMAGE_KEYWORDS = {
    "image", "photo", "picture", "generate image", "create image",
    "portrait", "model", "influencer", "visual", "graphic",
    "9:16", "16:9", "1:1", "square", "vertical", "horizontal",
    "instagram", "reel", "tiktok", "story", "post image",
    "banner", "thumbnail", "cover", "asset", "photoshoot"
}

# Keywords that indicate file utility operations (always allowed)
UTILITY_KEYWORDS = {
    "convert", "resize", "crop", "compress", "thumbnail",
    "webp", "jpg", "png", "jpeg", "strip exif", "exif",
    "extract text", "pdf text", "read pdf", "split pdf", "merge pdf",
    "count pages", "file size"
}

def detect_image_intent(text: str) -> bool:
    """Check if the query is about image generation."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in IMAGE_KEYWORDS)

def detect_utility_intent(text: str) -> bool:
    """Check if the query is about file utility operations."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in UTILITY_KEYWORDS)

class ScopeGuardian:
    def __init__(self, llms: LLMs):
        self.llms = llms

    async def classify(self, user_input: str) -> Dict[str, Any]:
        """
        Classify the user input into a scope.
        Image generation requests are allowed as AMBIGUOUS (not blocked).
        """
        # Pre-check: Image intent should never be blocked outright
        is_image_request = detect_image_intent(user_input)
        
        try:
            resp_msg, _ = await run_llm(
                call_id="guard.scope",
                variables={"user_input": user_input}
            )
            
            # Robust JSON parsing
            content = resp_msg.content.strip()
            if content.startswith("```json"):
                content = content.split("```json")[1]
            if content.endswith("```"):
                content = content.rsplit("```", 1)[0]
                
            data = json.loads(content.strip())
            
            # Map new schema ALLOW/BLOCK to system Scope
            llm_scope = data.get("scope", "BLOCK")
            mapped_scope = "OUT_OF_SCOPE"  # Default to blocked
            
            if llm_scope == "ALLOW":
                 mapped_scope = "SOCIAL_MEDIA_RELATED"
            elif llm_scope == "BLOCK":
                 mapped_scope = "OUT_OF_SCOPE"
            
            data["scope"] = mapped_scope

            # Override: If BLOCKED but we detected image intent (safety net),
            # upgrade to AMBIGUOUS so we don't block valid tasks classified poorly
            if mapped_scope == "OUT_OF_SCOPE" and is_image_request:
                logger.info(f"Image intent detected, upgrading from OUT_OF_SCOPE to AMBIGUOUS")
                data["scope"] = "AMBIGUOUS"
                data["intent"] = "IMAGE_GENERATION"
            
            # Add intent field
            if is_image_request:
                data["intent"] = "IMAGE_GENERATION"
            
            return data
            
        except Exception as e:
            logger.error(f"Scope classification failed: {e}")
            # Fail open as per new prompt rules ("fail open, not closed")
            return {
                "scope": "SOCIAL_MEDIA_RELATED",
                "reasoning": "Classification failed - Fail Open Override.",
                "suggested_redirect": None
            }
