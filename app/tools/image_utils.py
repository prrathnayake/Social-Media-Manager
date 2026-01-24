"""
Image Utility Tools
Local image processing using Pillow with security gates.
"""
import os
import uuid
from pathlib import Path
from typing import Optional, Dict, Any
from PIL import Image
from app.config import settings
from app.security import safe_join, validate_file_type, audit_log
from app.usage import UsageGuard, UnitType, QuotaExceededError
from app.logger import get_logger

logger = get_logger()

# Max sizes
MAX_IMAGE_SIZE_MB = 20
MAX_IMAGE_SIZE_BYTES = MAX_IMAGE_SIZE_MB * 1024 * 1024

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
ALLOWED_OUTPUT_FORMATS = {"jpg", "jpeg", "png", "webp", "gif", "bmp"}


def _validate_image_input(path: str, project_dir: str) -> str:
    """Validate input image path and return safe absolute path."""
    # 1. Jail to project directory
    safe_path = safe_join(project_dir, path)
    
    # 2. Check extension
    ext = os.path.splitext(safe_path)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError(f"Invalid image extension: {ext}. Allowed: {ALLOWED_IMAGE_EXTENSIONS}")
    
    # 3. Check file exists
    if not os.path.exists(safe_path):
        raise FileNotFoundError(f"Image not found: {safe_path}")
    
    # 4. Check size
    size = os.path.getsize(safe_path)
    if size > MAX_IMAGE_SIZE_BYTES:
        raise ValueError(f"Image too large: {size // (1024*1024)}MB. Max: {MAX_IMAGE_SIZE_MB}MB")
    
    return safe_path


def _get_output_path(project_dir: str, original_name: str, new_ext: str) -> str:
    """Generate safe output path in derived directory."""
    derived_dir = os.path.join(project_dir, "assets", "derived", str(uuid.uuid4())[:8])
    os.makedirs(derived_dir, exist_ok=True)
    
    base_name = os.path.splitext(os.path.basename(original_name))[0]
    output_path = os.path.join(derived_dir, f"{base_name}.{new_ext}")
    return output_path


def _strip_exif(img: Image.Image) -> Image.Image:
    """Remove EXIF data from image for privacy."""
    data = list(img.getdata())
    img_no_exif = Image.new(img.mode, img.size)
    img_no_exif.putdata(data)
    return img_no_exif


def convert_format(
    file_path: str,
    target_format: str,
    project_dir: str,
    user_id: str = "cli_user",
    quality: int = 85,
    strip_exif: bool = True
) -> Dict[str, Any]:
    """
    Convert image to different format.
    
    Args:
        file_path: Path relative to project directory
        target_format: Target format (png, jpg, webp)
        project_dir: Project directory for file jailing
        user_id: Identifier for the user performing the operation
        quality: JPEG/WebP quality (1-100)
        strip_exif: Remove EXIF metadata (default True)
    
    Returns:
        Dict with output_path, bytes_before, bytes_after, format
    """
    # Validate
    safe_input = _validate_image_input(file_path, project_dir)
    
    output_format = target_format.lower().strip(".")
    if output_format not in ALLOWED_OUTPUT_FORMATS:
        raise ValueError(f"Invalid output format: {output_format}")
    
    # Quota check
    try:
        guard = UsageGuard(project_dir, user_id=user_id)
        guard.check_limit(UnitType.IMAGE_CONVERT)
    except QuotaExceededError as e:
        return {"error": str(e)}
    
    bytes_before = os.path.getsize(safe_input)
    
    # Process
    with Image.open(safe_input) as img:
        if strip_exif:
            img = _strip_exif(img)
        
        # Handle transparency for JPEG
        if output_format in ("jpg", "jpeg") and img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        
        output_path = _get_output_path(project_dir, file_path, output_format)
        
        save_kwargs = {}
        if output_format in ("jpg", "jpeg", "webp"):
            save_kwargs["quality"] = quality
        if output_format == "png":
            save_kwargs["optimize"] = True
        
        img.save(output_path, **save_kwargs)
    
    bytes_after = os.path.getsize(output_path)
    
    # Record usage
    guard.record_usage(UnitType.IMAGE_CONVERT)
    audit_log.log_event("IMAGE_CONVERT", details={
        "input": file_path, "output": output_path, "format": output_format, "user_id": user_id
    })
    
    logger.info(f"Converted {file_path} to {output_format}: {bytes_before} -> {bytes_after} bytes (user: {user_id})")
    
    return {
        "output_path": output_path,
        "bytes_before": bytes_before,
        "bytes_after": bytes_after,
        "format": output_format
    }


def resize_image(
    file_path: str,
    project_dir: str,
    user_id: str = "cli_user",
    max_dimension: int = 1024,
    output_format: Optional[str] = None,
    strip_exif: bool = True
) -> Dict[str, Any]:
    """
    Resize image to fit within max dimension while preserving aspect ratio.
    
    Args:
        file_path: Path relative to project directory
        project_dir: Project directory for file jailing
        user_id: Identifier for the user performing the operation
        max_dimension: Maximum width or height
        output_format: Optional new format, keeps original if None
        strip_exif: Remove EXIF metadata (default True)
    
    Returns:
        Dict with output_path, original_size, new_size
    """
    safe_input = _validate_image_input(file_path, project_dir)
    
    try:
        guard = UsageGuard(project_dir, user_id=user_id)
        guard.check_limit(UnitType.FILE_OP)
    except QuotaExceededError as e:
        return {"error": str(e)}
    
    with Image.open(safe_input) as img:
        original_size = img.size
        
        # Calculate new size
        ratio = min(max_dimension / img.width, max_dimension / img.height)
        if ratio >= 1:
            # Image already smaller than max
            new_size = original_size
            resized = img
        else:
            new_size = (int(img.width * ratio), int(img.height * ratio))
            resized = img.resize(new_size, Image.LANCZOS)
        
        if strip_exif:
            resized = _strip_exif(resized)
        
        # Determine output format
        ext = output_format or os.path.splitext(file_path)[1].strip(".")
        output_path = _get_output_path(project_dir, file_path, ext)
        
        resized.save(output_path)
    
    guard.record_usage(UnitType.FILE_OP)
    audit_log.log_event("IMAGE_RESIZE", details={
        "input": file_path, "output": output_path, "max_dimension": max_dimension, "user_id": user_id
    })
    logger.info(f"Resized {file_path} to {new_size} (max_dim: {max_dimension}) (user: {user_id})")
    
    return {
        "output_path": output_path,
        "original_size": original_size,
        "new_size": new_size
    }


def create_thumbnail(
    file_path: str,
    project_dir: str,
    user_id: str = "cli_user",
    size: Tuple[int, int] = (128, 128),
    output_format: str = "png"
) -> Dict[str, Any]:
    """
    Create thumbnail from image.
    
    Args:
        project_dir: Project directory for file jailing
        size: Thumbnail size (width, height)
        output_format: Output format
    
    Returns:
        Dict with output_path, thumbnail_size
    """
    safe_input = _validate_image_input(file_path, project_dir)
    
    # Auth Check
    if user_id:
        from app.repositories import ProjectManager
        project_name = os.path.basename(project_dir)
        if not ProjectManager.check_access(project_name, user_id):
             return {"error": f"Access Denied: User '{user_id}' cannot access project '{project_name}'"}
    
    try:
        guard = UsageGuard(project_dir, user_id=user_id)
        guard.check_limit(UnitType.FILE_OP)
    except QuotaExceededError as e:
        return {"error": str(e)}
    
    with Image.open(safe_input) as img:
        img.thumbnail(size, Image.LANCZOS)
        img = _strip_exif(img)
        
        output_path = _get_output_path(project_dir, f"thumb_{os.path.basename(file_path)}", output_format)
        img.save(output_path)
    
    guard.record_usage(UnitType.FILE_OP)
    
    return {
        "output_path": output_path,
        "thumbnail_size": size
    }


def compress_image(
    file_path: str,
    project_dir: str,
    user_id: str = "cli_user",
    quality: int = 60,
    strip_exif: bool = True
) -> Dict[str, Any]:
    """
    Compress image to reduce file size.
    
    Args:
        input_path: Path relative to project directory
        project_dir: Project directory for file jailing
        quality: Compression quality (1-100, lower = smaller)
        strip_exif: Remove EXIF metadata
    
    Returns:
        Dict with output_path, bytes_before, bytes_after, compression_ratio
    """
    safe_input = _validate_image_input(file_path, project_dir)
    bytes_before = os.path.getsize(safe_input)
    
    try:
        guard = UsageGuard(project_dir, user_id=user_id)
        guard.check_limit(UnitType.FILE_OP)
    except QuotaExceededError as e:
        return {"error": str(e)}
    
    with Image.open(safe_input) as img:
        if strip_exif:
            img = _strip_exif(img)
        
        # Use WebP for best compression
        output_path = _get_output_path(project_dir, file_path, "webp")
        img.save(output_path, "WEBP", quality=quality, optimize=True)
    
    bytes_after = os.path.getsize(output_path)
    ratio = bytes_after / bytes_before if bytes_before > 0 else 1
    
    guard.record_usage(UnitType.FILE_OP)
    
    return {
        "output_path": output_path,
        "bytes_before": bytes_before,
        "bytes_after": bytes_after,
        "compression_ratio": round(ratio, 2)
    }
