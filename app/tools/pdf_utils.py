"""
PDF Utility Tools
Local PDF processing using pypdf with security gates.
"""
import os
import uuid
from pathlib import Path
from typing import Optional, Dict, Any, List
from app.config import settings
from app.security import safe_join, validate_file_type, audit_log
from app.usage import UsageGuard, UnitType, QuotaExceededError
from app.logger import get_logger

logger = get_logger()

# Max sizes
MAX_PDF_SIZE_MB = 30
MAX_PDF_SIZE_BYTES = MAX_PDF_SIZE_MB * 1024 * 1024
MAX_EXTRACTED_CHARS = 100000  # 100K chars max

try:
    from pypdf import PdfReader, PdfWriter
    PYPDF_AVAILABLE = True
except ImportError:
    PYPDF_AVAILABLE = False
    logger.warning("pypdf not installed. PDF utilities unavailable.")


def _validate_pdf_input(path: str, project_dir: str) -> str:
    """Validate input PDF path and return safe absolute path."""
    safe_path = safe_join(project_dir, path)
    
    ext = os.path.splitext(safe_path)[1].lower()
    if ext != ".pdf":
        raise ValueError(f"Invalid file type: {ext}. Expected .pdf")
    
    if not os.path.exists(safe_path):
        raise FileNotFoundError(f"PDF not found: {safe_path}")
    
    size = os.path.getsize(safe_path)
    if size > MAX_PDF_SIZE_BYTES:
        raise ValueError(f"PDF too large: {size // (1024*1024)}MB. Max: {MAX_PDF_SIZE_MB}MB")
    
    return safe_path


def _get_output_path(project_dir: str, original_name: str, ext: str) -> str:
    """Generate safe output path in derived directory."""
    derived_dir = os.path.join(project_dir, "assets", "derived", str(uuid.uuid4())[:8])
    os.makedirs(derived_dir, exist_ok=True)
    
    base_name = os.path.splitext(os.path.basename(original_name))[0]
    output_path = os.path.join(derived_dir, f"{base_name}.{ext}")
    return output_path


def _parse_page_range(pages: str, total_pages: int) -> List[int]:
    """Parse page range string like '1-3,7' into list of page indices (0-based)."""
    result = []
    for part in pages.split(","):
        part = part.strip()
        if "-" in part:
            start, end = part.split("-", 1)
            start = int(start) - 1  # Convert to 0-based
            end = int(end)  # Keep as-is for range
            result.extend(range(max(0, start), min(end, total_pages)))
        else:
            idx = int(part) - 1
            if 0 <= idx < total_pages:
                result.append(idx)
    return sorted(set(result))


def extract_text(
    pdf_path: str,
    project_dir: str,
    user_id: str = "cli_user",
    pages: Optional[str] = None,
    max_chars: int = MAX_EXTRACTED_CHARS
) -> Dict[str, Any]:
    """
    Extract text from PDF pages.
    
    Args:
        pdf_path: Path relative to project directory
        project_dir: Project directory for file jailing
        pages: Optional page range (e.g., "1-3,7"). Defaults to all.
        max_chars: Maximum characters to extract
    
    Returns:
        Dict with text_path, page_count, chars_extracted
    """
    if not PYPDF_AVAILABLE:
        return {"error": "pypdf not installed. Run: pip install pypdf"}
    
    safe_input = _validate_pdf_input(pdf_path, project_dir)
    
    try:
        guard = UsageGuard(project_dir, user_id=user_id)
        guard.check_limit(UnitType.PDF_EXTRACT)
    except QuotaExceededError as e:
        return {"error": str(e)}
    
    reader = PdfReader(safe_input)
    total_pages = len(reader.pages)
    
    # Determine which pages to extract
    if pages:
        page_indices = _parse_page_range(pages, total_pages)
    else:
        page_indices = list(range(total_pages))
    
    # Extract text
    extracted_text = []
    chars_count = 0
    
    for idx in page_indices:
        if chars_count >= max_chars:
            break
        
        page = reader.pages[idx]
        text = page.extract_text()
        
        # Handle None or empty
        if not text:
            continue
            
        remaining = max_chars - chars_count
        if len(text) > remaining:
            text = text[:remaining] + "\n[TRUNCATED]"
        
        extracted_text.append(f"--- Page {idx + 1} ---\n{text}")
        chars_count += len(text)
    
    # Write to file
    output_path = _get_output_path(project_dir, pdf_path, "txt")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(extracted_text))
    
    guard.record_usage(UnitType.PDF_EXTRACT)
    audit_log.log_event("PDF_EXTRACT", details={
        "input": pdf_path, "output": output_path, "pages": len(page_indices), "user_id": user_id
    })
    
    logger.info(f"Extracted {chars_count} chars from {len(page_indices)} pages of {pdf_path} (user: {user_id})")
    
    return {
        "text_path": output_path,
        "page_count": len(page_indices),
        "total_pages": total_pages,
        "chars_extracted": chars_count
    }


def count_pages(pdf_path: str, project_dir: str) -> Dict[str, Any]:
    """
    Get PDF metadata and page count.
    
    Args:
        pdf_path: Path relative to project directory
        project_dir: Project directory for file jailing
    
    Returns:
        Dict with page_count, metadata
    """
    if not PYPDF_AVAILABLE:
        return {"error": "pypdf not installed. Run: pip install pypdf"}
    
    safe_input = _validate_pdf_input(pdf_path, project_dir)
    
    reader = PdfReader(safe_input)
    metadata = reader.metadata or {}
    
    # Extract safe metadata
    safe_metadata = {}
    for key in ["/Title", "/Author", "/Subject", "/Creator"]:
        if key in metadata:
            safe_metadata[key.strip("/")] = str(metadata[key])[:200]
    
    return {
        "page_count": len(reader.pages),
        "metadata": safe_metadata
    }


def split_pdf(
    pdf_path: str,
    project_dir: str,
    pages: str,
    user_id: str = "cli_user"
) -> Dict[str, Any]:
    """
    Split PDF by extracting specific pages.
    
    Args:
        pdf_path: Path relative to project directory
        project_dir: Project directory for file jailing
        pages: Page range to extract (e.g., "1-3,7")
    
    Returns:
        Dict with output_path, pages_extracted
    """
    if not PYPDF_AVAILABLE:
        return {"error": "pypdf not installed. Run: pip install pypdf"}
    
    safe_input = _validate_pdf_input(pdf_path, project_dir)
    
    try:
        guard = UsageGuard(project_dir, user_id=user_id)
        guard.check_limit(UnitType.FILE_OP)
    except QuotaExceededError as e:
        return {"error": str(e)}
    
    reader = PdfReader(safe_input)
    writer = PdfWriter()
    
    page_indices = _parse_page_range(pages, len(reader.pages))
    
    for idx in page_indices:
        writer.add_page(reader.pages[idx])
    
    output_path = _get_output_path(project_dir, f"split_{os.path.basename(pdf_path)}", "pdf")
    
    with open(output_path, "wb") as f:
        writer.write(f)
    
    guard.record_usage(UnitType.FILE_OP)
    
    return {
        "output_path": output_path,
        "pages_extracted": len(page_indices)
    }
