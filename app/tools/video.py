"""
Remotion Video Generation Tool
Wrapper around Remotion CLI to generate programmatically via Python.
"""
import os
import json
import subprocess
import shutil
from typing import Dict, Any, Optional
from app.logger import get_logger
from app.config import settings
from app.security import safe_join

logger = get_logger()

# Path to Remotion project
# Assuming this tool runs from the project root
REMOTION_ROOT = os.path.join(os.getcwd(), "remotion_video_generator")
OUTPUT_DIR = os.path.join(os.getcwd(), "data", "generated_videos")

def generate_video(
    composition_id: str = "HelloWorld",
    props: Dict[str, Any] = None,
    output_filename: str = "video.mp4",
    timeout: int = 300
) -> str:
    """
    Generate a video using Remotion.
    
    Args:
        composition_id: The ID of the composition to render (e.g. "HelloWorld")
        props: Dictionary of props to pass to the React component
        output_filename: Name of the output file
        timeout: Max seconds to wait for render
        
    Returns:
        Absolute path to the generated video file
    """
    if props is None:
        props = {}
        
    # Ensure output directory exists
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    output_path = os.path.join(OUTPUT_DIR, output_filename)
    
    # Construct command
    # npx remotion render <CompositionID> <OutputPath> --props='{...}'
    
    cwd = REMOTION_ROOT
    if not os.path.exists(cwd):
        raise FileNotFoundError(f"Remotion project not found at {cwd}")
        
    # Serialize props to JSON
    props_json = json.dumps(props)
    
    # Try using direct binary path first for reliability
    remotion_bin = os.path.join(cwd, "node_modules", ".bin", "remotion")
    
    if os.path.exists(remotion_bin):
        cmd = [remotion_bin, "render"]
    else:
        logger.warning(f"Remotion binary not found at {remotion_bin}, falling back to npx")
        cmd = ["npx", "remotion", "render"]
        
    cmd.extend([
        "src/Root.tsx",
        composition_id,
        output_path,
        f"--props={props_json}",
        "--quiet" 
    ])
    
    logger.info(f"Starting Remotion render: {composition_id} -> {output_path}")
    logger.debug(f"Remotion props: {props_json}")
    
    try:
        # Run subprocess
        result = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True
        )
        
        if not os.path.exists(output_path):
             logger.error(f"Remotion command success but file missing: {result.stdout}")
             raise RuntimeError("Render appeared successful but output file is missing")
             
        logger.info(f"Video generated successfully: {output_path}")
        return output_path
        
    except subprocess.CalledProcessError as e:
        logger.error(f"Remotion render failed: {e.stderr}")
        raise RuntimeError(f"Video generation failed: {e.stderr}")
    except subprocess.TimeoutExpired:
        logger.error(f"Remotion render timed out after {timeout}s")
        raise TimeoutError("Video generation timed out")
    except Exception as e:
        logger.error(f"Unexpected error in generate_video: {e}")
        raise
