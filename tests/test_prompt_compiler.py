import pytest
import os
from app.prompt_compiler import PromptBuilder, PromptSpec

# Mock directory setup
@pytest.fixture
def mock_prompts_dir(tmp_path):
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    
    components_dir = prompts_dir / "components"
    components_dir.mkdir()
    
    shared_dir = prompts_dir / "shared"
    shared_dir.mkdir()
    
    default_dir = prompts_dir / "default"
    default_dir.mkdir()
    
    # Create valid component
    (components_dir / "test.md").write_text("Hello {{name}}", encoding="utf-8")
    
    # Create shared files
    (shared_dir / "base.md").write_text("SYSTEM", encoding="utf-8")
    
    return str(prompts_dir)

def test_build_success(mock_prompts_dir):
    builder = PromptBuilder(prompts_dir=mock_prompts_dir)
    
    # Register a dynamic test spec
    spec = PromptSpec(
        call_id="test.call",
        blocks=["shared/base.md", "components/test.md"],
        required_vars=["name"]
    )
    builder.registry.register(spec)
    
    result = builder.build("test.call", {"name": "World"})
    
    assert result["final_prompt"] == "SYSTEM\n\nHello World"
    assert result["model_role"] == "main"
    assert "shared/base.md" in result["meta"]["files_used"]

def test_missing_variable_in_spec(mock_prompts_dir):
    builder = PromptBuilder(prompts_dir=mock_prompts_dir)
    spec = PromptSpec(
        call_id="test.call",
        blocks=["shared/base.md"],
        required_vars=["name"]
    )
    builder.registry.register(spec)
    
    with pytest.raises(ValueError, match="Missing required variables"):
        builder.build("test.call", {})

def test_unresolved_placeholder(mock_prompts_dir):
    builder = PromptBuilder(prompts_dir=mock_prompts_dir)
    # File has {{name}} but spec doesn't require it (config error?)
    # or user passes empty dict
    
    spec = PromptSpec(
        call_id="test.call",
        blocks=["components/test.md"]
    )
    builder.registry.register(spec)
    
    with pytest.raises(ValueError, match="Unresolved placeholders"):
        builder.build("test.call", {})

def test_missing_file(mock_prompts_dir):
    builder = PromptBuilder(prompts_dir=mock_prompts_dir)
    spec = PromptSpec(
        call_id="test.fail",
        blocks=["shared/missing.md"]
    )
    builder.registry.register(spec)
    
    with pytest.raises(FileNotFoundError):
        builder.build("test.fail", {})
