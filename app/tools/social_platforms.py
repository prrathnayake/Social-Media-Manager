import time
from app.logger import get_logger

logger = get_logger()

def post_to_twitter(content: str):
    """Simulate posting to Twitter."""
    logger.info(f"[Twitter API] Posting: {content[:50]}...")
    time.sleep(0.5)
    return {"id": "tweet_12345", "status": "posted", "url": "https://twitter.com/user/status/12345"}

def post_to_instagram(image_path: str, caption: str):
    """Simulate posting to Instagram."""
    logger.info(f"[Instagram API] Posting image {image_path} with caption: {caption[:30]}...")
    time.sleep(0.5)
    return {"id": "ig_media_67890", "status": "posted", "url": "https://instagram.com/p/67890"}
