import re
from app.logger import get_logger
from langchain_core.messages import SystemMessage

logger = get_logger()

def get_image_filename(prompt: str, task_id: str, aspect_ratio: str = "1:1") -> str:
    """
    Generates a file-system safe name from the prompt.
    Format: Slug_AR_YYYYMMDD_TaskID.ext
    Example: SriLankanInfluencer_9x16_20260126_8f3d.png
    """
    from datetime import datetime
    
    # Clean Prompt Slug
    # Remove non-alphanumeric (keep spaces for splitting)
    clean = re.sub(r'[^a-zA-Z0-9\s]', '', prompt).strip().lower()
    words = clean.split()
    
    # Take max 5 words or 30 chars
    slug = "_".join(words[:5])
    if len(slug) > 30:
        slug = slug[:30]
        
    # Format Aspect Ratio (e.g. "16:9" -> "16x9")
    ar_slug = aspect_ratio.replace(":", "x")
    
    # Date YYYYMMDD
    date_str = datetime.now().strftime("%Y%m%d")
    
    # Append short hash for uniqueness
    short_id = task_id[:4]
    
    return f"{slug}_{ar_slug}_{date_str}_{short_id}.png"

async def generate_chat_title(summary: str, recent_messages: list, llms) -> str:
    """
    Generates a concise title for the chat using the Utility LLM.
    """
    from app.llm_controller import run_llm
    
    # Format messages for prompt variable
    msgs_text = ""
    for m in recent_messages[-3:]:
        role = "User" if m.type == "human" else "Agent"
        msgs_text += f"{role}: {str(m.content)[:100]}\n"
        
    try:
        # We need to manually construct the prompt structure if we don't use the graph's mechanism
        # But run_llm expects 'variables' to fit the registered spec.
        variables = {
            "summary": summary or "No summary yet.",
            "recent_messages": msgs_text
        }
        
        response_msg, _ = await run_llm(
            call_id="naming.chat_title",
            variables=variables,
            # messages arg is optional if we use variables+blocks, but run_llm builds it?
            # actually run_llm calls prompt_compiler.compile which builds messages.
            # So we just pass variables.
            llms=llms
        )
        
        from app.response_schema import parse_json_safe
        payload = parse_json_safe(response_msg.content or "")
        if isinstance(payload, dict) and payload.get("title"):
            return str(payload.get("title")).strip()
        title = (response_msg.content or "").strip().strip('"')
        return title
    except Exception as e:
        logger.warning(f"Failed to generate chat title: {e}")
        return "Untitled Chat"
