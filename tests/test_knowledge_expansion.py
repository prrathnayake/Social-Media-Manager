import pytest
import os
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
from app.processors import KnowledgeRouter

@pytest.mark.asyncio
async def test_expanded_categories_detection():
    # Setup: Assume real folders exist (integration test) OR mock os.listdir
    # Since we actually created them, let's test the real directory scanning logic
    
    # We must mock the LLM part, but rely on the actual filesystem for categories
    mock_llm = MagicMock()
    # Mock LLM response to pick 'ad_compliance'
    mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content='{"relevant_categories": ["ad_compliance"]}'))
    
    # Force absolute path to knowledge dir
    import app.config
    import os
    app.config.settings.knowledge_dir = os.path.abspath("knowledge")
    
    router = KnowledgeRouter(mock_llm)
    
    # 1. Check if new folders are detected
    cats = router.get_available_categories()
    print(f"Detected Categories: {cats} in {app.config.settings.knowledge_dir}")
    
    assert "branding_essentials" in cats
    assert "ad_compliance" in cats
    assert "visual_design_principles" in cats
    
    # 2. Simulate a run 
    with patch("app.processors.run_llm") as mock_run:
        mock_run.return_value = (MagicMock(content='{"relevant_categories": ["ad_compliance"]}'), {})
        
        selected = await router.run("Is this ad text compliant?")
        assert "ad_compliance" in selected
