"""
Verification for Domain Collisions and Sanity Checks.
"""
import pytest
from app.domain_tools import detect_domain

def test_design_social_overlap():
    # 1. Clear Design (Template)
    # "Social media template" -> Has keywords for SOCIAL (social media) and DESIGN (template)
    # Should resolve to DESIGN per tie-breaker
    dom, conf = detect_domain("create a social media template")
    assert dom == "DESIGN"
    
    # 2. Clear Social (Content)
    # "Social media caption" -> SOCIAL_CONTENT
    dom, conf = detect_domain("write a social media caption")
    assert dom == "SOCIAL_CONTENT"
    
    # 3. Explicit Design Asset
    # "Facebook ad banner" -> DESIGN (banner > ad?)
    # ADVERTISING has "facebook ad", DESIGN has "banner"
    # Let's see your heuristic. ADVERTISING might win if "facebook ad" is exact.
    # User rule said "If asset_type in {template, flyer...} -> DESIGN"
    # banner is in DESIGN keywords.
    dom, conf = detect_domain("design a facebook ad banner")
    assert dom == "DESIGN"

def test_locked_domain_logic():
    # Simulate logic in graph (unit test the concept, not the graph itself here)
    # Logic: locked = intent_confirmed or execution_mode == "EXECUTE"
    
    intent_confirmed = True
    execution_mode = "COLLECTING"
    locked = intent_confirmed or execution_mode == "EXECUTE"
    assert locked is True
    
    intent_confirmed = False
    execution_mode = "EXECUTE"
    locked = intent_confirmed or execution_mode == "EXECUTE"
    assert locked is True
    
    intent_confirmed = False
    execution_mode = "PROPOSE"
    locked = intent_confirmed or execution_mode == "EXECUTE"
    assert locked is False
