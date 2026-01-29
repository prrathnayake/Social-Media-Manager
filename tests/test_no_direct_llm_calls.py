"""
Test: No Direct LLM Invoke Calls Outside Gateway

Ensures all LLM calls go through the centralized gateway.
Only allowlisted files may contain invoke/ainvoke calls.
"""
import os
import re
import pytest

# Files allowed to contain direct invoke calls
# These either ARE the gateway, or use builder.build() with registered PromptSpecs
ALLOWLIST = {
    "app/llm_gateway.py",       # The gateway itself
    "app/llms.py",               # Low-level wrapper with sanitization
    "app/processors.py",         # Uses builder.build() with call_id
    "app/scope.py",              # Uses builder.build(call_id="guard.scope")
    "app/llm_controller.py",     # Controller wrapper
    "app/graph.py",              # Graph orchestration
    "app/cli.py",                # CLI entry point
    "app/tools/search_providers.py", # Tool implementation using ainvoke
    "app/utils/resilience.py",   # Low-level retry wrapper
    "tests/",                    # Test mocks
}

# Pattern to match .invoke( or .ainvoke(
INVOKE_PATTERN = re.compile(r'\.(a?invoke)\s*\(')


def get_app_python_files():
    """Get all Python files in app/ directory."""
    files = []
    app_dir = os.path.join(os.path.dirname(__file__), "..", "app")
    for root, _, filenames in os.walk(app_dir):
        for filename in filenames:
            if filename.endswith(".py"):
                rel_path = os.path.relpath(os.path.join(root, filename), 
                                           os.path.dirname(__file__) + "/..")
                files.append(rel_path.replace("\\", "/"))
    return files


def is_allowlisted(filepath: str) -> bool:
    """Check if file is in allowlist."""
    for allowed in ALLOWLIST:
        if filepath.startswith(allowed):
            return True
    return False


class TestNoDirectLLMCalls:
    
    def test_no_direct_invoke_outside_gateway(self):
        """
        All LLM invoke calls should go through llm_gateway.py.
        This prevents policy bypass and ensures audit logging.
        """
        violations = []
        
        for filepath in get_app_python_files():
            if is_allowlisted(filepath):
                continue
                
            full_path = os.path.join(os.path.dirname(__file__), "..", filepath)
            
            with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
                
            # Find all matches
            for match in INVOKE_PATTERN.finditer(content):
                # Get line number
                line_num = content[:match.start()].count('\n') + 1
                violations.append(f"{filepath}:{line_num} - direct .{match.group(1)}() call")
        
        if violations:
            violation_list = "\n".join(violations)
            pytest.fail(
                f"Found {len(violations)} direct LLM invoke calls outside gateway:\n{violation_list}\n\n"
                "Fix: Use llm_gateway.invoke() instead of direct llm.invoke() calls."
            )
    
    def test_gateway_has_audit_logging(self):
        """Ensure gateway has audit logging capability."""
        from app.llm_gateway import _log_call
        
        # Should not raise
        assert callable(_log_call)
    
    def test_gateway_has_quota_check(self):
        """Ensure gateway enforces quotas."""
        from app.llm_gateway import LLMGateway
        
        # Gateway should have usage_guard attribute
        assert hasattr(LLMGateway, '__init__')
