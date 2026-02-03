import time
import requests
import json
from app.config import settings
from app.logger import get_logger
from app.usage import UsageGuard, UnitType, QuotaExceededError
import os

logger = get_logger()

def generate_image(prompt: str, aspect_ratio: str = "1:1") -> str:
    """
    Calls Kie.ai Nano Banana Pro API to generate an image.
    
    Args:
        prompt: Descriptive text for the image.
        aspect_ratio: Image aspect ratio (e.g., "1:1", "16:9").
        
    Returns:
        str: URL of the generated image.
        
    Raises:
        Exception: If API key is missing or generation fails.
    """
    if not settings.kie_api_key:
        msg = "Error: KIE_API_KEY not found in settings. Please add it to .env"
        logger.error(msg)
        return msg

    base_url = "https://api.kie.ai/api/v1/jobs"
    headers = {
        "Authorization": f"Bearer {settings.kie_api_key}",
        "Content-Type": "application/json"
    }
    
    # 1. Create Task
    create_url = f"{base_url}/createTask"
    payload = {
        "model": "nano-banana-pro",
        "input": {
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "resolution": "1K",
            "output_format": "png"
        }
    }
    
    logger.info(f"[Nano Banana Pro] Sending request to {create_url}")
    logger.debug(f"[Nano Banana Pro] Payload: {json.dumps(payload, indent=2)}")
    
    # --- USAGE GUARD ---
    try:
         # Use global context for project dir and user_id
         guard = UsageGuard()
         guard.check_limit(UnitType.IMAGE_JOB)
         # Record happens only on success
    except QuotaExceededError as e:
         return f"Error: Usage limit exceeded. {e}"
    # -------------------
    
    try:
        max_attempts = 3
        resp = None
        for attempt in range(max_attempts):
            try:
                resp = requests.post(create_url, headers=headers, json=payload, timeout=20)
                if 500 <= resp.status_code < 600:
                    raise requests.exceptions.RequestException(f"Server error {resp.status_code}")
                break
            except requests.exceptions.RequestException as e:
                logger.warning(f"[Nano Banana Pro] CreateTask attempt {attempt + 1} failed: {e}")
                if attempt == max_attempts - 1:
                    raise
                time.sleep(min(2 * (attempt + 1), 5))
        
        # DEBUG: Log full response for troubleshooting
        logger.debug(f"[Nano Banana Pro] Response Status: {resp.status_code}")
        logger.debug(f"[Nano Banana Pro] Response Body: {resp.text}")
        
        resp.raise_for_status()
        data = resp.json()
        
        if data.get("code") != 200:
            msg = data.get('message') or data.get('msg') or "Unknown API Error"
            from app.events import emit
            emit("error", f"Image generation failed: {msg}")
            raise Exception(f"API Error: {msg}\nRaw: {resp.text[:200]}")
            
        task_id = data["data"]["taskId"]
        logger.info(f"[Nano Banana Pro] Task created: {task_id}")
        
        # Emit lifecycle event
        from app.events import emit
        emit("tool", f"Image generation task created (ID: {task_id[:8]}...)")
        
        # Persist Job ID for recovery (simple JSONL append)
        try:
            from datetime import datetime
            job_log = os.path.join(settings.data_dir, "nano_jobs.jsonl")
            os.makedirs(settings.data_dir, exist_ok=True)
            with open(job_log, "a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "task_id": task_id,
                    "prompt": prompt,
                    "timestamp": datetime.now().isoformat(),
                    "status": "created"
                }) + "\n")
        except Exception as e:
            logger.warning(f"Failed to persist job ID: {e}")
        
    except Exception as e:
        logger.error(f"[Nano Banana Pro] Creation failed: {e}")
        from app.events import emit
        emit("error", f"Image generation creation failed: {str(e)}")
        return f"Error creating image task: {str(e)}"
        
    # 2. Poll Status
    emit("tool", "Waiting for image generation to complete...")
    poll_url = f"{base_url}/recordInfo"
    
    start_time = time.time()
    timeout_seconds = 60
    attempt = 0
    
    while time.time() - start_time < timeout_seconds:
        attempt += 1
        sleep_time = min(2 * attempt, 5) # Backoff cap at 5s
        time.sleep(sleep_time)
        
        try:
            poll_resp = requests.get(f"{poll_url}?taskId={task_id}", headers=headers, timeout=10)
            
            # Handle transient 5xx errors
            if 500 <= poll_resp.status_code < 600:
                logger.warning(f"[Nano Banana Pro] Transient error {poll_resp.status_code}, retrying...")
                continue
                
            poll_resp.raise_for_status()
            p_data = poll_resp.json()
            
            if p_data.get("code") != 200:
                 logger.warning(f"[Nano Banana Pro] Polling API non-200: {p_data.get('message')}")
                 continue # Retry on API soft errors
                 
            state = p_data["data"]["state"]
            logger.debug(f"[Nano Banana Pro] Task {task_id} state: {state}")
            
            if state == "success":
                result_json = json.loads(p_data["data"]["resultJson"])
                image_url = result_json["resultUrls"][0]
                logger.info(f"[Nano Banana Pro] Success! Remote URL: {image_url}")
                
                logger.info(f"[Nano Banana Pro] Success! Remote URL: {image_url}")
                
                # 3. Download and Save Locally
                try:
                    from app.context import get_project_dir
                    from app.naming import get_image_filename
                    
                    project_dir = get_project_dir() or settings.data_dir
                    # If project_dir is just data/projects (root), maybe we want deeper? 
                    # Assuming get_project_dir returns the specific project path "data/projects/001"
                    
                    assets_dir = os.path.join(project_dir, "assets")
                    os.makedirs(assets_dir, exist_ok=True)
                    
                    # Generate filename from prompt + task_id
                    filename = get_image_filename(prompt, task_id, aspect_ratio=aspect_ratio)
                    local_path = os.path.join(assets_dir, filename)
                    
                    logger.info(f"[Nano Banana Pro] Downloading to {local_path}...")
                    img_resp = requests.get(image_url, stream=True, timeout=30)
                    img_resp.raise_for_status()
                    
                    with open(local_path, 'wb') as f:
                        for chunk in img_resp.iter_content(chunk_size=8192):
                            f.write(chunk)
                            
                    logger.info(f"[Nano Banana Pro] Saved locally at {local_path}")
                    
                    # --- RECORD USAGE ---
                    guard.record_usage(UnitType.IMAGE_JOB)
                    # --------------------

                    return f"Image generated and saved to: {local_path} (Remote: {image_url})"
                    
                except Exception as e:
                    logger.error(f"[Nano Banana Pro] Failed to download asset: {e}")
                    # Fallback to returning remote URL if download fails
                    return f"Image generated (Remote Only - Download Failed): {image_url}"

            elif state == "fail":
                fail_msg = p_data["data"].get("failMsg", "Unknown error")
                logger.error(f"[Nano Banana Pro] Task failed: {fail_msg}")
                return f"Error generating image: {fail_msg}"
                
        except requests.exceptions.RequestException as e:
            logger.warning(f"[Nano Banana Pro] Network error during poll, retrying: {e}")
            continue
            
        except Exception as e:
            logger.error(f"[Nano Banana Pro] Unexpected polling error: {e}")
            return f"Error polling image status: {str(e)}"
            
    return f"Error: Image generation timed out after {timeout_seconds} seconds."
