from enum import Enum
from typing import Dict, Any, Optional
import json
from langchain_core.messages import SystemMessage
from langchain_openai import ChatOpenAI
from app.prompt_compiler import builder
from app.logger import get_logger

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
    def __init__(self, llm: ChatOpenAI):
        self.llm = llm

    def classify(self, user_input: str) -> Dict[str, Any]:
        """
        Classify the user input into a scope.
        Image generation requests are allowed as AMBIGUOUS (not blocked).
        """
        # Pre-check: Image intent should never be blocked outright
        is_image_request = detect_image_intent(user_input)
        
        try:
            prompt_data = builder.build(
                call_id="guard.scope",
                variables={"user_input": user_input}
            )
            
            resp = self.llm.invoke([
                SystemMessage(content=prompt_data["final_prompt"])
            ])
            
            # Robust JSON parsing
            content = resp.content.strip()
            if content.startswith("```json"):
                content = content.split("```json")[1]
            if content.endswith("```"):
                content = content.rsplit("```", 1)[0]
                
            data = json.loads(content.strip())
            
            # Override: If LLM says OUT_OF_SCOPE but we detected image intent,
            # upgrade to AMBIGUOUS and ask for social media context
            if data.get("scope") == "OUT_OF_SCOPE" and is_image_request:
                logger.info(f"Image intent detected, upgrading from OUT_OF_SCOPE to AMBIGUOUS")
                data["scope"] = "AMBIGUOUS"
                data["intent"] = "IMAGE_GENERATION"
                data["suggested_redirect"] = "What platform is this image for (Instagram, TikTok, LinkedIn)? And what's the purpose (post, ad, story, profile)?"
            
            # Add intent field
            if is_image_request:
                data["intent"] = "IMAGE_GENERATION"
            
            return data
            
        except Exception as e:
            logger.error(f"Scope classification failed: {e}")
            # Fail open (safe) or closed?
            # User requirement: "Hard guard". So maybe fail to AMBIGUOUS or safe default?
            # Let's default to SOCIAL_MEDIA_RELATED for greetings/short errors to avoid annoying blocks,
            # OR strict default. Given "Unrelated work" concern, maybe AMBIGUOUS is safer.
            return {
                "scope": "AMBIGUOUS",
                "reasoning": "Classification failed due to error.",
                "suggested_redirect": None
            }
