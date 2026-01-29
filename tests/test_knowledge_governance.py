import pytest
import shutil
import os
import json
from unittest.mock import MagicMock, patch, AsyncMock
from app.processors import KnowledgeRouter
from datetime import datetime, timedelta

# Constants
TEST_KNOWLEDGE_DIR = "tests/data/knowledge_gov"
MANIFEST_PATH = os.path.join(TEST_KNOWLEDGE_DIR, "KNOWLEDGE_MANIFEST.md")

@pytest.fixture
def setup_teardown():
    if os.path.exists(TEST_KNOWLEDGE_DIR):
        shutil.rmtree(TEST_KNOWLEDGE_DIR)
    os.makedirs(TEST_KNOWLEDGE_DIR, exist_ok=True)
    
    # Create Folders
    os.makedirs(os.path.join(TEST_KNOWLEDGE_DIR, "ad_compliance"), exist_ok=True)
    os.makedirs(os.path.join(TEST_KNOWLEDGE_DIR, "branding"), exist_ok=True)
    os.makedirs(os.path.join(TEST_KNOWLEDGE_DIR, "stale_topic"), exist_ok=True)
    
    # Create Manifest
    manifest_data = {
        "ad_compliance": {
            "purpose": "Legal checks",
            "triggers": ["ads", "legal"],
            "forbidden": ["brainstorming"],
            "priority": 1,
            "last_reviewed": datetime.now().strftime("%Y-%m-%d")
        },
        "branding": {
            "purpose": "Brand voice",
            "triggers": ["colors", "voice"],
            "forbidden": ["code"],
            "priority": 5,
            "last_reviewed": datetime.now().strftime("%Y-%m-%d")
        },
        "stale_topic": {
            "purpose": "Old stuff",
            "triggers": ["history"],
            "priority": 3,
            "last_reviewed": (datetime.now() - timedelta(days=100)).strftime("%Y-%m-%d")
        }
    }
    
    with open(MANIFEST_PATH, "w") as f:
        f.write("```json\n" + json.dumps(manifest_data) + "\n```")
        
    import app.config
    app.config.settings.knowledge_dir = TEST_KNOWLEDGE_DIR
    
    yield
    
    if os.path.exists(TEST_KNOWLEDGE_DIR):
        shutil.rmtree(TEST_KNOWLEDGE_DIR)

@pytest.mark.asyncio
async def test_governance_priority_and_decay(setup_teardown):
    """Verify loading manifest, priority sorting, and decay detection (in validation)."""
    
    mock_llm = MagicMock()
    # Mock return: selecting branding AND ad_compliance
    # The router should sort them by priority (1 then 5)
    mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content='{"relevant_categories": ["branding", "ad_compliance"], "reasoning": "Both apply"}'))
    
    router = KnowledgeRouter(mock_llm)
    
    # 1. Verify Manifest Loading
    assert router.manifest is not None
    assert "ad_compliance" in router.manifest
    
    # 2. Verify Run Priority Sorting
    with patch("app.processors.run_llm") as mock_run:
        mock_run.return_value = (MagicMock(content='{"relevant_categories": ["branding", "ad_compliance"], "reasoning": "Both apply"}'), {})
        
        # We manually inspect the system prompt argument to check for Decay Warning
        selected = await router.run("I need legal ads with branding")
        
        # Priority: Ad Compliance (1) > Branding (5)
        # Input to router was [branding, ad_compliance], Output should be [ad_compliance, branding]
        assert selected == ["ad_compliance", "branding"]
        
        # 3. Verify Decay Warning in System Prompt (passed via rules_context)
        call_args = mock_run.call_args
        variables = call_args[1]['variables']
        system_prompt = variables.get('rules_context', '')
        
        assert "stale_topic" in system_prompt
        assert "[WARNING: STALE]" in system_prompt
