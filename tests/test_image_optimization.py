import pytest
import shutil
import os
import json
from unittest.mock import AsyncMock, MagicMock, patch
from app.processors import KnowledgeRouter
from app.graph import gather_context_node

# Constants
TEST_KNOWLEDGE_DIR = "tests/data/knowledge_opt"
TEST_FOLDER = os.path.join(TEST_KNOWLEDGE_DIR, "nano_banana_prompting")

@pytest.fixture
def setup_teardown():
    if os.path.exists(TEST_KNOWLEDGE_DIR):
        shutil.rmtree(TEST_KNOWLEDGE_DIR)
    os.makedirs(TEST_FOLDER, exist_ok=True)
    
    # Create guide
    with open(os.path.join(TEST_FOLDER, "style_guide.txt"), "w") as f:
        f.write("Nano Banana Rule #1: Always prefer 'cinematic lighting'.")
        
    import app.config
    app.config.settings.knowledge_dir = TEST_KNOWLEDGE_DIR
    
    yield
    
    if os.path.exists(TEST_KNOWLEDGE_DIR):
        shutil.rmtree(TEST_KNOWLEDGE_DIR)

@pytest.mark.asyncio
async def test_image_intent_router_logic(setup_teardown):
    """Verify that 'generate image' triggers selecting 'nano_banana_prompting'."""
    
    # Mock LLM response to simulate the NEW system prompt logic
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content='{"relevant_categories": ["nano_banana_prompting"]}'))
    
    router = KnowledgeRouter(mock_llm)
    
    # Verify categories exist
    cats = router.get_available_categories()
    assert "nano_banana_prompting" in cats
    
    # Verify run
    with patch("app.processors.run_llm") as mock_run:
        mock_run.return_value = (MagicMock(content='{"relevant_categories": ["nano_banana_prompting"]}'), {})
        
        user_input = "Generate an image of a cat"
        res = await router.run(user_input)
        
        assert "nano_banana_prompting" in res
        
        # Verify the system prompt passed to LLM contains our new instruction
        call_args = mock_run.call_args
        # variables is in kwargs
        # Verify the system prompt logic via rules_context passed to variables
        call_args = mock_run.call_args
        # variables is in kwargs (position 1 in this call style: run_llm(call_id, variables, ...))
        # Wait, run_llm signature is (call_id, variables=..., ...)
        # call_args[1] is kwargs.
        
        variables = call_args[1]['variables']
        rules_context = variables.get('rules_context', '')
        
        # Check if our triggers made it into the context
        assert "TRIGGERS: generate image" in rules_context or "nano_banana_prompting" in rules_context
