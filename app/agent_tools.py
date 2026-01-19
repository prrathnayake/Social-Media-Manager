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

logger = get_logger()

# Instantiate agents
# We need to initialize preferences. For tools, we assume the default data dir.
prefs_mgr = PreferencesManager(settings.data_dir)

content_gen = ContentGenerator(prefs_manager=prefs_mgr)
media_proc = MediaProcessor()
scheduler = Scheduler()

@tool
def generate_social_content(topic: str, platform: str) -> str:
    """
    Generate text content for a social media post.
    
    Args:
        topic: The subject or topic of the post (e.g., "AI Agents", "New Product Launch")
        platform: The target platform (e.g., "Twitter", "LinkedIn", "Instagram")
        
    Returns:
        str: The generated post draft.
    """
    logger.info(f"Tool call: generate_social_content(topic={topic}, platform={platform})")
    return content_gen.generate_content(topic, platform)

@tool
def generate_media_asset(
    subject: str,
    action: str,
    scene: str,
    style: str,
    aspect_ratio: str,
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
        lighting: Lighting conditions (optional).
        camera: Camera angle/lens (optional).
        must_keep: Specific elements to include (brand colors, logos).
        must_avoid: Elements to exclude.
        
    Returns:
        str: URL or path to the generated asset.
    """
    # Build Constraint-First Prompt
    final_prompt = f"""
Main subject: {subject}
Action: {action}
Scene: {scene}
Style: {style}
Camera: {camera} Lighting: {lighting}
Must keep: {must_keep}
Must avoid: {must_avoid}
Output: aspect ratio {aspect_ratio}
"""
    logger.info(f"Tool call: generate_media_asset(subject={subject}, style={style})")
    return media_proc.generate_media(final_prompt.strip(), "image")

@tool
def schedule_post(content: str, time_str: str) -> str:
    """
    Schedule a post for a specific time.
    
    Args:
        content: The text content of the post.
        time_str: The scheduled time as a string (ISO format preferred).
        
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
    return scheduler.schedule_post(content, dt)
