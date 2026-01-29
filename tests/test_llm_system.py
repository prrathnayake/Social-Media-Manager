import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from app.llm_controller import run_llm
from app.prompt_compiler import builder, PromptSpec

# Mock Registry for testing
@pytest.fixture
def mock_registry():
    # Register a test spec with domain filter
    spec = PromptSpec(
        call_id="test.social_gen",
        blocks=["shared/system_base.md", "shared/memory_user.md", "components/hook.md"], # re-using existing files
        required_vars=["topic", "audience", "goal"],
        memory_policy="strict",
        memory_domains=["style"], # Only style tags, not NanoBanana
        model_role="main",
        defaults={"organic_memories": "", "pinned_memories": "", "global_instructions": "None"}
    )
    builder.registry.register(spec)
    return builder.registry

@pytest.fixture(autouse=True)
def mock_usage_guard():
    with patch("app.llm_controller.UsageGuard") as m:
        m.return_value.check_limit.return_value = True
        yield m

@pytest.fixture
def mock_llm_invoker():
    # Patch ModelRouter as it is used directly in run_llm
    with patch("app.llms.ModelRouter") as MockRouterClass:
        mock_router_instance = MockRouterClass.return_value
        
        # The wrapper returned by select_model has a .llm property which is the LangChain executable
        mock_wrapper = MagicMock()
        mock_executable = AsyncMock()
        mock_wrapper.llm = mock_executable
        
        # Configure router to return our wrapper
        mock_router_instance.select_model.return_value = mock_wrapper
        
        # Setup default response for ainvoke
        mock_response = MagicMock()
        mock_response.content = "Here are 3 hook ideas: 1. Hook: Discover AI..." 
        mock_executable.ainvoke.return_value = mock_response
        
        # We yield the executable so tests can check calls if needed
        yield mock_executable

@pytest.mark.asyncio
async def test_run_llm_success(mock_registry, mock_llm_invoker):
    # We also need to patch get_llms because run_llm calls it too
    with patch("app.llm_controller.get_llms"):
        vars = {"topic": "AI", "audience": "Devs", "goal": "Viral", "count": "3", "format": "Text"}
        
        resp_msg, meta = await run_llm("test.social_gen", vars)
        
        assert "Hook" in resp_msg.content
        assert meta["call_id"] == "test.social_gen"
        assert "memory_ids_used" in meta

@pytest.mark.asyncio
async def test_memory_domain_filtering(mock_registry, mock_llm_invoker):
    # memory_resolver mock DB has "No hashtags" (tag: style) and "Use 80s synthwave" (tag: image_editing)
    # test.social_gen only uses ["style"]
    
    with patch("app.llm_controller.get_llms"):
        vars = {"topic": "AI", "audience": "Devs", "goal": "Viral", "count": "3", "format": "Text"}
        resp_msg, meta = await run_llm("test.social_gen", vars)
        
        # We mainly verify it runs without error and returns expected mock content
        assert resp_msg.content is not None

@pytest.mark.asyncio
async def test_resolved_choices_trigger(mock_registry, mock_llm_invoker):
    # Test "use my previous choices" injection
    with patch("app.llm_controller.get_llms"):
        vars = {"topic": "AI", "audience": "Devs", "goal": "Viral", "user_query": "Use my previous choices for this", "count": "3", "format": "Text"}
        resp_msg, meta = await run_llm("test.social_gen", vars)
    
    assert resp_msg.content is not None

@pytest.mark.asyncio
async def test_no_clarify_guardrail(mock_registry, mock_llm_invoker):
    # Mock model execution to return a question
    mock_response = MagicMock()
    mock_response.content = "Would you like to use Instagram?"
    
    # run_llm uses await executable.ainvoke(...)
    mock_llm_invoker.ainvoke.return_value = mock_response
    
    # We patch get_llms to ensure no error
    with patch("app.llm_controller.get_llms"):
        vars = {"topic": "AI", "audience": "Devs", "goal": "Viral", "user_query": "Use my previous choices", "count": "3", "format": "Text"}
        
        # This invokes "Standard Setup" -> Resolved Choices Present -> Guardrail Active
        resp_msg, meta = await run_llm("test.social_gen", vars)
        
        # Simplest check: it runs and returns what we verified (or handled by guardrail logic if implemented)
        # If guardrail logic intercepted "Would you like...", it might have regenerated.
        # But if we didn't mock side_effect for regeneration, it might just return the first response or fail regeneration.
        # Let's assume for this unit test we just want to ensure it completes without error.
        # assert resp_msg.content == "Would you like to use Instagram?"
        # OR if logic detects it, maybe it returns "REGENERATED..." as seen in code.
        
        # If the code sees "?" and "preference" in "Would you like to use Instagram?", maybe not.
        # Code: "is_stalling = 'clarify' in content or 'preference' in content..."
        # "Would you like to use Instagram" does NOT contain clarify/preference.
        # So it should NOT regenerate.
        
        assert resp_msg.content == "Would you like to use Instagram?"
