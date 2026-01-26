"""
Heuristic tools for detecting Creative Domain and Job Type.
Prioritizes code-based detection over LLM guessing.
"""
from typing import Tuple, Dict, Any, Optional
import re
from app.specs import DOMAINS, UNKNOWN_DOMAIN

# --- KEYWORD MAPS ---
DOMAIN_KEYWORDS = {
    "BRANDING": ["brand", "logo", "identity", "palette", "typography", "tone of voice", "branding", "brand kit"],
    "DESIGN": ["design", "poster", "flyer", "social template", "social media template", "banner", "menu", "mockup", "card", "template", "flyer design"],
    "ILLUSTRATION": ["illustration", "draw", "sketch", "character", "mascot", "icon", "art"],
    "ECOMMERCE": ["product", "shop", "store", "listing", "shopify", "woo", "amazon", "goods"],
    "SOCIAL_CONTENT": ["post", "caption", "reel", "tiktok", "story", "content calendar", "tweet", "linkedin", "instagram", "social media"],
    "ADVERTISING": ["ad", "creative", "hook", "offer", "landing page copy", "facebook ad", "cpm", "run an ad"],
    "VIDEO": ["video", "script", "storyboard", "shotlist", "youtube", "editing"],
    "PHOTO": ["photo", "shoot", "camera", "picture", "image", "retouch"],
    "WEB": ["website", "landing page", "ui", "ux", "wireframe", "seo", "page"],
    "PRINT": ["print", "sticker", "label", "signage", "packaging", "brochure"],
    "PRESENTATION": ["deck", "presentation", "slides", "powerpoint", "keynote", "pitch"],
    "COPYWRITING": ["copy", "write", "email", "blog", "article", "newsletter", "sms"],
    "STRATEGY": ["strategy", "plan", "roadmap", "launch", "audit"],
    "ANALYTICS": ["report", "data", "kpi", "metrics", "analysis"],
    "OPS_SCHEDULING": ["schedule", "timeline", "calendar", "posting"]
}

JOB_TYPE_KEYWORDS = {
    "brand_kit": ["brand kit", "identity system"],
    "logo": ["logo", "logomark"],
    "instagram_post": ["instagram post", "ig post"],
    "linkedin_post": ["linkedin post"],
    "product_listing": ["product description", "listing"],
    "blog_post": ["blog post", "article"],
    "email_sequence": ["email sequence", "drip campaign"],
    "ad_creative": ["ad creative", "facebook ad"],
    "landing_page": ["landing page", "sales page"]
}

# --- 2. VALIDATION (Fail Fast) ---
missing_domains = set(DOMAINS) - set(DOMAIN_KEYWORDS.keys())
extra_domains = set(DOMAIN_KEYWORDS.keys()) - set(DOMAINS)
if missing_domains:
    raise ValueError(f"DOMAIN_KEYWORDS missing domains: {missing_domains}")
if extra_domains:
    raise ValueError(f"DOMAIN_KEYWORDS has extra domains: {extra_domains}")

def _has_kw(text_lower: str, kw: str) -> bool:
    kw = kw.lower().strip()
    if " " in kw: # Multi-word phrase -> strict substring
        return kw in text_lower
    # Single word -> regex word boundary
    return re.search(rf"\b{re.escape(kw)}\b", text_lower) is not None

def detect_domain(text: str) -> Tuple[str, float]:
    """
    Detects creative domain from text using keyword density.
    Returns (domain, confidence).
    """
    text_lower = text.lower()
    scores = {d: 0.0 for d in DOMAINS}
    
    # 1. Keyword Matching
    for domain, keywords in DOMAIN_KEYWORDS.items():
        for kw in keywords:
            if _has_kw(text_lower, kw):
                # Boost confidence for phrases vs words
                weight = 0.3 if " " in kw else 0.15 
                scores[domain] += weight
                
    # 2. Normalize and Find Best
    best_domain = UNKNOWN_DOMAIN
    best_score = 0.0
    
    for domain, score in scores.items():
        # Cap at 1.0
        final_score = min(1.0, score)
        if final_score > best_score:
            best_score = final_score
            best_domain = domain
            
    # Threshold (0.3 requires at least 1 phrase OR 2 words)
    # Use 0.25 to debug if it's dropping a word
    if best_score < 0.25:
        return UNKNOWN_DOMAIN, 0.0

    # --- TIE-BREAKER LOGIC (Score-Based) ---
    def _near(a: float, b: float, margin: float = 0.15) -> bool:
        return (a + margin) >= b

    design_score = scores.get("DESIGN", 0.0)
    social_score = scores.get("SOCIAL_CONTENT", 0.0)
    ads_score = scores.get("ADVERTISING", 0.0)
    
    # 1. DESIGN vs (SOCIAL or ADVERTISING)
    # If explicit artifact noun is present, prefer DESIGN if scores are close
    design_artifacts = ["banner", "flyer", "poster", "template", "mockup", "card", "menu"]
    has_artifact = any(_has_kw(text_lower, a) for a in design_artifacts)
    
    if has_artifact:
        # Check collision with SOCIAL
        if best_domain == "SOCIAL_CONTENT" and _near(design_score, social_score):
             return "DESIGN", max(best_score, design_score)
        # Check collision with ADVERTISING
        if best_domain == "ADVERTISING" and _near(design_score, ads_score):
             return "DESIGN", max(best_score, design_score)

    return best_domain, best_score

def detect_job_type(text: str) -> Tuple[Optional[str], float]:
    """
    Detects specific job type from text.
    Returns (job_type_snake_case, confidence).
    """
    text_lower = text.lower()
    
    for job, keywords in JOB_TYPE_KEYWORDS.items():
        for kw in keywords:
            if _has_kw(text_lower, kw): # Use safe matcher
                return job, 0.9 
                
    return None, 0.0

def extract_brief_patch(text: str, domain: str) -> Dict[str, Any]:
    """
    Domain-scoped heuristic extraction.
    Only extracts fields allowed in the domain's schema.
    """
    from app.specs import get_allowed_keys
    allowed = get_allowed_keys(domain)
    
    patch = {}
    text_lower = text.lower()
    
    # helper
    def add_if_allowed(k, v):
        if k in allowed: patch[k] = v

    # 1. Platform (Used in SOCIAL, ADVERTISING, DESIGN, BRANDING)
    platforms = ["instagram", "tiktok", "linkedin", "twitter", "facebook", "youtube", "shopify", "amazon", "pinterest"]
    for p in platforms:
        if _has_kw(text_lower, p):
            add_if_allowed("platform", p)
            break
            
    # 2. Aspect Ratio (DESIGN, VIDEO, PHOTO, SOCIAL)
    if "16:9" in text: add_if_allowed("aspect_ratio", "16:9")
    elif "9:16" in text: add_if_allowed("aspect_ratio", "9:16")
    elif "1:1" in text: add_if_allowed("aspect_ratio", "1:1")
    elif _has_kw(text_lower, "portrait"): add_if_allowed("aspect_ratio", "9:16")
    elif _has_kw(text_lower, "landscape"): add_if_allowed("aspect_ratio", "16:9")
    elif _has_kw(text_lower, "square"): add_if_allowed("aspect_ratio", "1:1")

    # 3. Domain Specifics
    if domain == "BRANDING":
        # Simple industry extraction?
        # Maybe too risky for heuristic. Let's keep it safe.
        pass
        
    if domain == "VIDEO":
         if _has_kw(text_lower, "short"): add_if_allowed("duration", "short")
         if _has_kw(text_lower, "long form"): add_if_allowed("duration", "long")

    return patch
