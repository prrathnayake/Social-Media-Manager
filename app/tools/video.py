"""
Remotion Video Generation Tool
Wrapper around Remotion CLI to generate programmatically via Python.

Security & Correctness Hardening (based on deep review):
- Entry point: src/index.ts (not src/Root.tsx)
- Props: passed via temp JSON file (not inline)
- Output: safe_join for path traversal protection
- Logging: --log=warn (documented) instead of --quiet (undocumented)
- Concurrency: configurable via parameter
"""
import os
import json
import subprocess
import tempfile
import uuid
import re
from typing import Dict, Any, Optional
from app.logger import get_logger
from app.config import settings
from app.security import safe_join

logger = get_logger()

# Path to Remotion project
REMOTION_ROOT = os.path.join(os.getcwd(), "remotion_video_generator")
OUTPUT_DIR = os.path.join(os.getcwd(), "data", "generated_videos")

# Filename validation: alphanumeric, hyphens, underscores only
SAFE_FILENAME_PATTERN = re.compile(r'^[a-zA-Z0-9_-]+$')
ALLOWED_EXTENSIONS = {'.mp4', '.webm', '.gif'}


def _validate_filename(filename: str) -> str:
    """
    Validate and sanitize output filename to prevent path traversal.
    Returns a safe filename or raises ValueError.
    """
    # Split name and extension
    base, ext = os.path.splitext(filename)
    
    # Reject path separators and traversal attempts
    if '/' in filename or '\\' in filename or '..' in filename:
        raise ValueError(f"Invalid filename: path separators not allowed")
    
    # Validate extension
    if ext.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Invalid extension '{ext}'. Allowed: {ALLOWED_EXTENSIONS}")
    
    # Validate base name
    if not SAFE_FILENAME_PATTERN.match(base):
        # Generate a safe UUID-based name instead
        logger.warning(f"Unsafe filename '{base}', generating UUID-based name")
        base = str(uuid.uuid4())[:8]
    
    return f"{base}{ext.lower()}"


def ensure_browser() -> bool:
    """
    Ensure Chrome Headless Shell is installed before rendering.
    Run this during startup/warmup to avoid download delays during requests.
    """
    try:
        cmd = ["npx", "remotion", "browser", "ensure"]
        result = subprocess.run(
            cmd,
            cwd=REMOTION_ROOT,
            capture_output=True,
            text=True,
            timeout=120
        )
        if result.returncode == 0:
            logger.info("Browser preflight: Chrome Headless Shell ready")
            return True
        else:
            logger.warning(f"Browser preflight warning: {result.stderr}")
            return False
    except Exception as e:
        logger.error(f"Browser preflight failed: {e}")
        return False


def generate_video(
    composition_id: str = "HelloWorld",
    props: Dict[str, Any] = None,
    output_filename: str = "video.mp4",
    timeout: int = 300,
    concurrency: Optional[int] = None,
    log_level: str = "warn"
) -> str:
    """
    Generate a video using Remotion.
    
    Args:
        composition_id: The ID of the composition to render (e.g. "HelloWorld")
        props: Dictionary of props to pass to the React component
        output_filename: Name of the output file (validated for safety)
        timeout: Max seconds to wait for render
        concurrency: Number of CPU threads (1 to cpu_count, default: Remotion decides)
        log_level: Logging verbosity ("error", "warn", "info", "verbose")
        
    Returns:
        Absolute path to the generated video file
    """
    if props is None:
        props = {}
    
    # Validate and sanitize output filename
    safe_filename = _validate_filename(output_filename)
    
    # Ensure output directory exists
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # Use safe_join to prevent path traversal
    output_path = safe_join(OUTPUT_DIR, safe_filename)
    
    # Verify Remotion project exists
    cwd = REMOTION_ROOT
    if not os.path.exists(cwd):
        raise FileNotFoundError(f"Remotion project not found at {cwd}")
    
    # Write props to temp JSON file (safer than inline, handles large payloads)
    props_file = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.json',
            delete=False,
            dir=cwd  # Keep in project dir for Remotion access
        ) as f:
            json.dump(props, f)
            props_file = f.name
        
        # Determine Remotion binary
        remotion_bin = os.path.join(cwd, "node_modules", ".bin", "remotion")
        
        if os.path.exists(remotion_bin):
            cmd = [remotion_bin, "render"]
        else:
            logger.warning(f"Remotion binary not found at {remotion_bin}, falling back to npx")
            cmd = ["npx", "remotion", "render"]
        
        # Build command with explicit entry point (src/index.ts)
        # Remotion CLI: npx remotion render <entry-point> <composition-id> <output>
        entry_point = os.path.join(cwd, "src", "index.ts")
        cmd.extend([
            entry_point,
            composition_id,
            output_path,
            f"--props={props_file}",
            f"--log={log_level}"  # Use documented --log flag, not --quiet
        ])
        
        # Add concurrency if specified
        if concurrency is not None:
            cmd.append(f"--concurrency={concurrency}")
        
        logger.info(f"Starting Remotion render: {composition_id} -> {output_path}")
        logger.debug(f"Remotion props file: {props_file}")
        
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
    finally:
        # Clean up temp props file
        if props_file and os.path.exists(props_file):
            try:
                os.remove(props_file)
            except Exception:
                pass
