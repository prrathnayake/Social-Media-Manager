"""
Central definition for Creative Domains, Minimum Specs, and Validation Rules.
This module is the SINGLE SOURCE OF TRUTH for the domain taxonomy.
"""
from typing import Dict, List, Any, Tuple

# --- 1. TAXONOMY ---
DOMAINS = [
    "BRANDING", "DESIGN", "ILLUSTRATION", "ECOMMERCE",
    "SOCIAL_CONTENT", "ADVERTISING", "VIDEO", "PHOTO",
    "WEB", "PRINT", "PRESENTATION", "COPYWRITING",
    "STRATEGY", "ANALYTICS", "OPS_SCHEDULING"
]

# Fallback
UNKNOWN_DOMAIN = "UNKNOWN"

# --- 2. MINIMUM SPECS ---
# Fields required to be non-empty in `domain_brief` before execution
DOMAIN_MIN_SPEC: Dict[str, List[str]] = {
    "BRANDING": ["brand_name", "industry", "vibe"],
    "DESIGN": ["asset_type", "platform", "aspect_ratio"],
    "ILLUSTRATION": ["subject", "style", "mood"],
    "ECOMMERCE": ["product_type", "platform", "goal"],
    "SOCIAL_CONTENT": ["platform", "goal", "audience"],
    "ADVERTISING": ["platform", "offer", "audience"],
    "VIDEO": ["platform", "duration", "style"],
    "PHOTO": ["subject", "style", "aspect_ratio"],
    "WEB": ["page_type", "goal", "audience"],
    "PRINT": ["asset_type", "size", "finish"],
    "PRESENTATION": ["deck_type", "audience", "goal"],
    "COPYWRITING": ["deliverable_type", "audience", "tone"],
    "STRATEGY": ["objective", "audience", "constraints"],
    "ANALYTICS": ["goal", "data_sources", "timeframe"],
    "OPS_SCHEDULING": ["platform", "cadence", "timezone"],
    "UNKNOWN": [] # Special handling usually
}

# --- 3. DOMAIN DEFAULTS ---
# Applied if user says "you decide" or fields are missing in permissive modes
DOMAIN_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "BRANDING": {
        "platform": "instagram", # Most common for visual branding
        "aspect_ratio": "1:1"
    },
    "DESIGN": {
        "platform": "instagram",
        "aspect_ratio": "1080x1350"
    },
    "SOCIAL_CONTENT": {
        "platform": "instagram",
        "aspect_ratio": "1:1"
    },
    "ECOMMERCE": {
        "platform": "shopify",
        "goal": "conversion"
    },
    "PHOTO": {
        "aspect_ratio": "3:2",
        "style": "cinematic"
    }
}

# --- 4. VALIDATION SCHEMA ---
# Allowed keys for patch validation to prevent pollution
# Start with a permissive baseline + specific fields
COMMON_KEYS = {"topic", "tone", "audience", "goal", "style", "extra_instructions"}

DOMAIN_ALLOWED_KEYS: Dict[str, set] = {
    "BRANDING": COMMON_KEYS | {"brand_name", "industry", "vibe", "color_palette", "typography"},
    "DESIGN": COMMON_KEYS | {"asset_type", "platform", "aspect_ratio", "dimensions"},
    "ILLUSTRATION": COMMON_KEYS | {"subject", "mood", "art_style", "composition"},
    "ECOMMERCE": COMMON_KEYS | {"product_type", "product_name", "platform", "features", "offer"},
    "SOCIAL_CONTENT": COMMON_KEYS | {"platform", "caption", "hashtags", "post_type"},
    "ADVERTISING": COMMON_KEYS | {"platform", "offer", "cta", "hook"},
    "VIDEO": COMMON_KEYS | {"platform", "duration", "script", "visuals"},
    "PHOTO": COMMON_KEYS | {"subject", "lighting", "camera", "aspect_ratio"},
    "WEB": COMMON_KEYS | {"page_type", "sections", "wireframe"},
    "PRINT": COMMON_KEYS | {"asset_type", "size", "material", "finish"},
    "PRESENTATION": COMMON_KEYS | {"deck_type", "slides", "theme"},
    "COPYWRITING": COMMON_KEYS | {"deliverable_type", "word_count", "format"},
    "STRATEGY": COMMON_KEYS | {"objective", "kpis", "channels"},
    "ANALYTICS": COMMON_KEYS | {"metrics", "data_sources", "report_format"},
    "OPS_SCHEDULING": COMMON_KEYS | {"platform", "cadence", "timezone", "start_date"}
}

def get_allowed_keys(domain: str) -> set:
    return DOMAIN_ALLOWED_KEYS.get(domain, COMMON_KEYS)

def validate_and_patch_domain_brief(brief: Dict[str, Any], patch: Dict[str, Any], domain: str) -> Tuple[Dict[str, Any], List[str]]:
    """
    Applies a patch to the domain brief with strict validation.
    Returns: (updated_brief, error_messages)
    """
    from copy import deepcopy
    new_brief = deepcopy(brief)
    errors = []
    
    allowed = get_allowed_keys(domain)
    
    def _is_safe(val, depth=1):
        if depth > 2: return False, "Depth limit exceeded"
        if isinstance(val, str) and len(val) > 300:
             return False, f"String limit exceeded ({len(val)} chars)"
        if isinstance(val, dict):
            for v in val.values():
                ok, reason = _is_safe(v, depth + 1)
                if not ok: return False, reason
        if isinstance(val, list):
            for v in val:
                ok, reason = _is_safe(v, depth + 1)
                if not ok: return False, reason
        return True, None

    for key, value in patch.items():
        if key not in allowed:
            errors.append(f"Ignored restricted key: {key}")
            continue
            
        safe, reason = _is_safe(value)
        if not safe:
             errors.append(f"Rejected key '{key}': {reason}")
             continue
             
        new_brief[key] = value
        
    return new_brief, errors
