"""
Tool Policy
Intent-based tool routing and validation.
"""
from typing import List, Dict, Set, Optional
from enum import Enum
from app.logger import get_logger

logger = get_logger()

# Tools that are always allowed (read-only or non-destructive)
SAFE_TOOLS: List[str] = [
    "calc",
    "search_project_docs"
]

TOOL_POLICY: Dict[str, List[str]] = {
    "IMAGE_GENERATION": [
        "generate_media_asset",
        "update_image_brief",
        "analyze_image",
        "search_web",
        "generate_video"
    ],
    "BRAND_DESIGN_PACKAGE": [
        "generate_media_asset",
        "update_image_brief",
        "analyze_image",
        "search_web"
    ],
    "POST_CREATION": [
        "generate_social_content",
        "schedule_post",
        "search_web"
    ],
    "NEWS_POST": [
        "search_web",
        "generate_social_content"
    ],
    "SCHEDULE_POST": [
        "schedule_post"
    ],
    "UTILITY_FILE_OP": [
        "analyze_image"
    ],
    "CHAT_ONLY": [
        "calc",
        "save_memory",
        "forget_memory"
    ]
}

# --- DOMAIN TOOL POLICY (Defense in Depth) ---
DOMAIN_TOOLS_MAP: Dict[str, List[str]] = {
    "BRANDING": ["generate_media_asset", "search_web", "analyze_image"],
    "DESIGN": ["generate_media_asset", "update_image_brief", "analyze_image"],
    "ILLUSTRATION": ["generate_media_asset", "analyze_image"],
    "ECOMMERCE": ["generate_social_content", "generate_media_asset", "schedule_post", "search_web"],
    "SOCIAL_CONTENT": ["generate_social_content", "schedule_post", "search_web", "generate_media_asset"],
    "ADVERTISING": ["generate_media_asset", "generate_social_content", "search_web", "generate_video"],
    "VIDEO": ["search_web", "generate_media_asset", "generate_video"], # Remotion video gen tool
    "PHOTO": ["generate_media_asset", "analyze_image"],
    "WEB": ["generate_media_asset", "search_web"],
    "PRINT": ["generate_media_asset", "search_web"],
    "PRESENTATION": ["generate_media_asset", "search_web"],
    "COPYWRITING": ["search_web"],
    "STRATEGY": ["search_web", "calc"],
    "ANALYTICS": ["calc", "search_web"],
    "OPS_SCHEDULING": ["schedule_post", "calc"],
    "UNKNOWN": [] # No tools for unknown
}

def get_domain_allowed_tools(domain: str) -> List[str]:
    return DOMAIN_TOOLS_MAP.get(domain, [])

# Keyword → tool/intent aliases (normalize variations)
ALIASES: Dict[str, str] = {
    # Image format aliases → image_convert
    "png": "image_convert",
    "jpg": "image_convert",
    "jpeg": "image_convert",
    "webp": "image_convert",
    "gif": "image_convert",
    "to png": "image_convert",
    "to jpg": "image_convert",
    "to webp": "image_convert",
    # Image operation aliases
    "pic": "image",
    "photo": "image",
    "picture": "image",
    "resize": "image_resize",
    "shrink": "image_resize",
    "scale": "image_resize",
    "compress": "image_compress",
    "smaller": "image_compress",
    "thumb": "image_thumbnail",
    # PDF aliases → pdf_extract_text
    "extract text": "pdf_extract_text",
    "text from pdf": "pdf_extract_text",
    "pdf text": "pdf_extract_text",
    "read pdf": "pdf_extract_text",
    "get text": "pdf_extract_text",
    "ocr": "pdf_extract_text",
    # PDF operations
    "pages": "pdf_count_pages",
    "split": "pdf_split",
}

# Filler words to strip
FILLER_WORDS = {"pls", "please", "hey", "can you", "could you", "i want to", "i need to", "help me"}

def normalize_input(text: str) -> str:
    """
    Normalize user input for routing.
    - lowercase
    - trim whitespace
    - remove filler words
    - collapse synonyms
    """
    text = text.lower().strip()
    
    # Remove filler words
    for filler in FILLER_WORDS:
        text = text.replace(filler, "")
    
    # Collapse multiple spaces
    text = " ".join(text.split())
    
    return text

def resolve_alias(text: str) -> Optional[str]:
    """Check if text matches any alias and return the tool name."""
    text_lower = text.lower()
    for alias, tool in ALIASES.items():
        if alias in text_lower:
            return tool
    return None

# Keywords for detecting utility file operations
UTILITY_KEYWORDS: Set[str] = {
    # Image operations
    "convert", "resize", "crop", "compress", "thumbnail",
    "webp", "jpg", "png", "jpeg", "gif",
    "strip exif", "exif", "metadata",
    # PDF operations
    "extract text", "pdf text", "read pdf", "get text from pdf",
    "split pdf", "merge pdf", "pdf pages", "count pages",
    # General file ops
    "file size", "hash", "checksum"
}


def detect_utility_intent(text: str) -> bool:
    """Check if the query is about file utility operations."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in UTILITY_KEYWORDS)


def get_allowed_tools(intent: str) -> List[str]:
    """Get list of allowed tool names for an intent."""
    return TOOL_POLICY.get(intent, [])


def validate_tool_for_intent(tool_name: str, intent: str) -> bool:
    """Check if a tool is allowed for the given intent."""
    allowed = get_allowed_tools(intent)
    if not allowed:
        # If no policy defined, allow (permissive)
        return True
    return tool_name in allowed


def select_best_intent(text: str, current_intent: Optional[str] = None) -> str:
    """
    Determine the best intent for the given text.
    Uses keyword matching as first pass.
    """
    text_lower = text.lower()
    
    # Check for utility operations first
    if detect_utility_intent(text):
        return "UTILITY_FILE_OP"
    
    # Check for image generation (from scope.py)
    from app.scope import detect_image_intent
    if detect_image_intent(text):
        return "IMAGE_GENERATION"
    
    # Check for research indicators
    research_keywords = {"research", "find out", "look up", "search for", "what is", "who is"}
    if any(kw in text_lower for kw in research_keywords):
        return "RESEARCH"
    
    # Default to content generation for social media context
    return "CONTENT_GENERATION"


class ToolRouter:
    """
    Routes user requests to appropriate tool subsets.
    Implements 2-step routing: classify intent → narrow tool set.
    """
    
    def __init__(self, max_tools_per_call: int = 3, max_retries: int = 1):
        self.max_tools_per_call = max_tools_per_call
        self.max_retries = max_retries
        self.call_count = 0
    
    def route(self, text: str, current_intent: Optional[str] = None) -> Dict:
        """
        Route text to intent and allowed tools.
        
        Returns:
            Dict with 'intent' and 'allowed_tools'
        """
        intent = select_best_intent(text, current_intent)
        allowed_tools = get_allowed_tools(intent)
        
        logger.info(f"ToolRouter: Intent={intent}, Allowed tools={allowed_tools}")
        
        return {
            "intent": intent,
            "allowed_tools": allowed_tools,
            "is_utility": intent == "UTILITY_FILE_OP"
        }
    
    def validate_call(self, tool_name: str, intent: str) -> bool:
        """
        Validate a tool call and track count.
        
        Returns:
            True if call is allowed, False otherwise.
        """
        if self.call_count >= self.max_tools_per_call:
            logger.warning(f"Max tool calls ({self.max_tools_per_call}) reached for this turn")
            return False
        
        if not validate_tool_for_intent(tool_name, intent):
            logger.warning(f"Tool {tool_name} not allowed for intent {intent}")
            return False
        
        self.call_count += 1
        return True
    
    def reset(self):
        """Reset call count for new turn."""
        self.call_count = 0

class ToolPolicy:
    """
    Static policy enforcer for tool access based on user tier.
    """
    @staticmethod
    def allow(tool_name: str, user_tier: str) -> bool:
        """
        Check if tool is allowed for the user's tier.
        For now, we allow all tools for all tiers, but this is the hook for enforcement.
        Future: Block 'generate_image' for free tier if needed.
        """
        # Example restriction (commented out for now):
        # if user_tier == "free" and tool_name == "generate_image":
        #     return False
        return True
