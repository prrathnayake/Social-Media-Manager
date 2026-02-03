"""
Agent Tools Module
Wraps sub-agent functionality into LangChain tools for the orchestrator.
"""
from langchain_core.tools import tool
from agents.content_generator import ContentGenerator
from agents.media_processor import MediaProcessor
from agents.scheduler import Scheduler
from app.logger import get_logger

from memory.preferences import PreferencesManager
from app.config import settings
import json

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional, List
from langchain_community.tools.tavily_search import TavilySearchResults

@tool
async def search_web(query: str) -> str:
    """
    Search the web for real-time information.
    Useful for checking news, stats, pricing, or verifying facts.
    """
    from app.tools.search_providers import get_search_provider
    try:
        provider = get_search_provider()
        results = await provider.search(query, max_results=3)
        
        # Handle simple error return from provider
        if isinstance(results, list) and len(results) == 1 and results[0]["url"] == "error":
             return str(results[0]["content"])

        out = []
        for r in results:
            out.append(f"- {r.get('content')} (Source: {r.get('url')})")
        return "\n".join(out)
    except Exception as e:
        logger.error(f"Search failed: {e}")
        return f"Search error: {e}"

class PromptState(Enum):
    GATHERING = "gathering"
    READY = "ready"
    GENERATING = "generating"

@dataclass
class ImageBrief:
    """Structured container for image generation parameters."""
    subject: Optional[str] = None
    action: Optional[str] = None
    scene: Optional[str] = None
    style: Optional[str] = None
    aspect_ratio: str = "1:1"
    lighting: str = "balanced"
    camera: str = "standard"
    must_keep: str = ""
    must_avoid: str = ""

    def is_complete(self) -> bool:
        """Check if all core fields are present."""
        return all([self.subject, self.action, self.scene, self.style])

    def missing_fields(self) -> list[str]:
        """Return list of missing core fields."""
        required = {"subject": self.subject, "action": self.action, "scene": self.scene, "style": self.style}
        return [k for k, v in required.items() if not v]

logger = get_logger()

# Instantiate agents
# We need to initialize preferences. For tools, we assume the default data dir.
prefs_mgr = PreferencesManager(settings.data_dir)

content_gen = ContentGenerator(prefs_manager=prefs_mgr)
media_proc = MediaProcessor()
scheduler = Scheduler()

@tool
async def generate_social_content(topic: str, platform: str) -> str:
    """
    Generate text content for a social media post.
    
    Args:
        topic: The subject or topic of the post (e.g., "AI Agents", "New Product Launch")
        platform: The target platform (e.g., "Twitter", "LinkedIn", "Instagram")
        
    Returns:
        str: The generated post draft.
    """
    logger.info(f"Tool call: generate_social_content(topic={topic}, platform={platform})")
    return await content_gen.generate_content(topic, platform)

@tool
async def generate_media_asset(
    subject: str,
    action: str,
    scene: str,
    style: str,
    aspect_ratio: str,
    media_type: str = "image",
    lighting: str = "balanced",
    camera: str = "standard",
    must_keep: str = "",
    must_avoid: str = ""
) -> str:
    """
    Generate an image/video asset using a structured brief.
    All core fields (subject, action, scene, style, aspect_ratio) must be detailed.
    
    Args:
        subject: The main subject (person, object).
        action: What is happening / pose.
        scene: Location and background details.
        style: Artistic style (e.g., "cinematic", "photorealistic", "illustration").
        aspect_ratio: Format (e.g., "1:1", "16:9", "9:16").
        media_type: "image" or "video" (default: "image").
        lighting: Lighting conditions (optional).
        camera: Camera angle/lens (optional).
        must_keep: Specific elements to include (brand colors, logos).
        must_avoid: Elements to exclude.
        
    Returns:
        str: URL or path to the generated asset.
    """
    # Strict Validation
    missing = []
    if not subject or len(subject) < 3: missing.append("subject")
    if not action or len(action) < 3: missing.append("action")
    if not scene or len(scene) < 3: missing.append("scene")
    if not style or len(style) < 3: missing.append("style")
    
    if missing:
        error_msg = f"TRANSITION DENIED: Cannot generate image. Missing required fields: {', '.join(missing)}. Please GATHER these details first."
        logger.warning(f"Generation blocked: {error_msg}")
        return error_msg

    # Build Prompt via LLM (Nano Banana Pro Optimization)
    try:
        from app.llm_controller import run_llm
        from app.llms import build_llms
        from app.rag import GlobalRAG
        
        # We need LLMs instance. Since tools are stateless functions in LangChain usually, 
        # we might need to get global or pass it? 
        # app.llms.build_llms() handles global caching effectively.
        
        llms = build_llms(settings)
        
        # Fetch Global Instructions
        global_instructions = ""
        try:
             # Use GlobalRAG to find relevant prompt engineering guidelines
             rag = GlobalRAG(openai_api_key=settings.openai_api_key)
             docs = rag.search("Nano Banana prompt engineering instructions", k=2)
             if docs:
                 global_instructions = "\n".join([d.page_content for d in docs])
                 logger.info(f"Retrieved {len(docs)} global instruction blocks.")
        except Exception as e:
             logger.warning(f"Failed to fetch global instructions: {e}")

        response_msg, _ = await run_llm(
            call_id="tool.image_builder",
            variables={
                "subject": subject,
                "action": action,
                "scene": scene,
                "style": style,
                "aspect_ratio": aspect_ratio,
                "camera": camera,
                "lighting": lighting,
                "must_keep": must_keep,
                "must_avoid": must_avoid,
                "global_instructions": global_instructions
            },
            llms=llms,
            bypass_cache=True # Always fresh generation
        )
        
        from app.response_schema import parse_json_safe
        payload = parse_json_safe(response_msg.content or "")
        if isinstance(payload, dict) and payload.get("prompt"):
            final_prompt = str(payload.get("prompt")).strip()
        else:
            final_prompt = (response_msg.content or "").strip()
        logger.info(f"LLM-Enhanced Prompt: {final_prompt[:100]}...")
        
    except Exception as e:
        logger.error(f"Prompt optimization failed: {e}. Falling back to basic constraint prompt.")
        final_prompt = f"{subject} doing {action} in {scene}. Style: {style}. {camera}, {lighting}. Aspect Ratio: {aspect_ratio}"
        if must_keep: final_prompt += f" Must keep: {must_keep}."
        if must_avoid: final_prompt += f" Must avoid: {must_avoid}."

    logger.info(f"Tool call: generate_media_asset(subject={subject}, style={style}, type={media_type})")
    # media_proc is synchronous? If so, it might block event loop.
    # But if media_proc uses requests, it IS blocking. 
    # Ideally should thread it, but for now we accept it.
    return media_proc.generate_media(final_prompt, media_type, aspect_ratio=aspect_ratio)

@tool
def update_image_brief(
    subject: Optional[str] = None,
    action: Optional[str] = None,
    scene: Optional[str] = None,
    style: Optional[str] = None,
    aspect_ratio: Optional[str] = None,
    lighting: Optional[str] = None,
    camera: Optional[str] = None,
    must_keep: Optional[str] = None,
    must_avoid: Optional[str] = None
) -> str:
    """
    Update the current image brief with gathered details.
    Use this incrementally as you learn more from the user.
    Do NOT call generate_media_asset until the brief is complete (subject, action, scene, style).
    """
    # This tool is intercepted by the graph to update state.
    # We return a JSON string of the updates.
    updates = {k: v for k, v in locals().items() if v is not None}
    logger.debug(f"Tool call: update_image_brief(updates={list(updates.keys())})")
    return f"BRIEF_UPDATE: {json.dumps(updates)}"

@tool
def schedule_post(content: str, time_str: str, project_dir: Optional[str] = None) -> str:
    """
    Schedule a post for a specific time.
    
    Args:
        content: The text content of the post.
        time_str: The scheduled time as a string (ISO format preferred).
        project_dir: (Internal) Project directory for isolation.
        
    Returns:
        str: Confirmation message.
    """
    # Simple parse for now
    import datetime
    try:
         # Try to parse ISO format, fallback to current time + delay if needed
        dt = datetime.datetime.fromisoformat(time_str)
    except ValueError:
        # Fallback for demo: treat as "now"
        dt = datetime.datetime.now()
        
    logger.info(f"Tool call: schedule_post(len_content={len(content)}, time={dt})")
    return scheduler.schedule_post(content, dt, project_dir)


@tool
async def generate_video(
    composition_id: str,
    title_text: str = "Launch Day",
    subtitle_text: str = "Coming Soon",
    primary_color: str = "#FF5733",
    output_filename: str = "video.mp4"
) -> str:
    """
    Generate a video using Remotion (React + Node.js based video renderer).
    
    🎬 Remotion Capabilities:
    - Programmatic video creation using React + JavaScript
    - Dynamic videos (data-driven, personalized, template-based)
    - Full control over animations (frame-accurate)
    - Image, video, text, SVG, Lottie composition
    - Audio control (music, SFX, timing)
    - Multiple formats (MP4, WebM, GIF, vertical 9:16, etc.)
    
    Typical uses:
    - Social media videos (Reels, TikTok, Shorts)
    - Ads & creatives at scale
    - Personalized videos (name, product, stats)
    - Explainer / SaaS demo videos
    - Automated content pipelines
    
    Args:
        composition_id: The Remotion composition to render (e.g., "HelloWorld", "PromoVideo")
        title_text: Main title text to display in the video
        subtitle_text: Subtitle or tagline text
        primary_color: Hex color for branding (e.g., "#FF5733")
        output_filename: Name of the output MP4 file
        
    Returns:
        str: Absolute path to the generated video file
    """
    from app.tools.video import generate_video as remotion_generate
    import asyncio
    
    logger.info(f"Tool call: generate_video(composition={composition_id}, title={title_text})")
    
    props = {
        "titleText": title_text,
        "subtitleText": subtitle_text,
        "primaryColor": primary_color
    }
    
    # Remotion is synchronous subprocess, run in executor to not block
    loop = asyncio.get_event_loop()
    try:
        result = await loop.run_in_executor(
            None,
            lambda: remotion_generate(
                composition_id=composition_id,
                props=props,
                output_filename=output_filename
            )
        )
        return f"✅ Video generated successfully: {result}"
    except Exception as e:
        logger.error(f"Video generation failed: {e}")
        return f"❌ Video generation failed: {str(e)}"
