"""
Content Generator Agent
Handles text prompt creation for social media posts.
"""
from typing import Dict, Any, Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from app.config import settings
from app.logger import get_logger
from app.llm_controller import run_llm
from memory.preferences import PreferencesManager

logger = get_logger()

class ContentGenerator:
    def __init__(self, prefs_manager: Optional[PreferencesManager] = None, llm=None):
        self._llm = llm
        self.prefs = prefs_manager
        
    @property
    def llm(self):
        # We now use run_llm which manages its own LLM instances
        return None

    async def generate_content(self, topic: str, platform: str) -> str:
        """
        Generates content for a specific topic and platform using templates and preferences.
        """
        logger.info(f"Generating {platform} content for topic: {topic}")
        
        # 1. Retrieve Template
        template_key = f"{platform.lower()}_post"
        template = None
        if self.prefs:
            template = self.prefs.get_template(template_key)
        
        # Fallback if no template found
        if not template:
            logger.warning(f"No template found for {template_key}, using default.")
            template = "Create a {platform} post about {topic}."

        # 2. Retrieve User Preferences and Context
        user_prefs = {}
        context_data = {}
        
        if self.prefs:
            user_prefs = self.prefs.load_preferences()
            context_data = self.prefs.load_context()
        
        # Context can override prefs or provide additional data
        # Merge policies: Context > Prefs > Defaults
        
        tone = context_data.get("tone") or user_prefs.get("tone", "professional")
        hashtags = context_data.get("hashtags") or user_prefs.get("hashtags", "#AI #Tech")
        
        # Prepare data for replacement
        data = {
            "topic": topic,
            "platform": platform,
            "tone": tone,
            "hashtags": hashtags,
            **user_prefs,     # Allow accessing other prefs
            **context_data    # Allow accessing other context
        }
        
        # 3. Format Prompt
        # Use str.format() to safe_substitute would be better, but let's do a robust replace loop
        # for known keys to avoid KeyErrors with simple .format() if keys missing
        formatted_prompt = template
        for key, value in data.items():
            if isinstance(value, str):
                formatted_prompt = formatted_prompt.replace(f"{{{key}}}", value)
        
        logger.info(f"Constructed Prompt: {formatted_prompt}")

        try:
            resp_msg, _ = await run_llm(
                call_id="hooks.generate", # Unified spec for content generation
                variables={
                    "platform": platform,
                    "topic": topic,
                    "tone": tone,
                    "hashtags": hashtags,
                    "prompt": formatted_prompt
                },
                messages=[
                    SystemMessage(content=f"You are a social media content expert. Tone: {tone}"),
                    HumanMessage(content=formatted_prompt)
                ]
            )
            content = resp_msg.content
            logger.info(f"Generated content length: {len(content)}")
            return content
        except Exception as e:
            logger.error(f"Error generating content: {e}")
            return f"Error generation content for {topic}"
