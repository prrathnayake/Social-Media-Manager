"""
Verification Test for User Feedback Fixes
"""
import sys
import os
import traceback

# Ensure project root is in path
sys.path.insert(0, os.getcwd())

import app
print(f"DEBUG: app package from {app.__file__}")

# 1. Verify Agent Tools Import
def test_agent_tools_import():
    print("Testing import app.agent_tools...")
    try:
        from app.agent_tools import update_image_brief
        # Check if json was imported (implicit check)
        print("✅ Agent tools imported successfully.")
    except Exception as e:
        print(f"❌ Agent tools import failed: {e}")
        traceback.print_exc()
        sys.exit(1)

# 2. Verify Content Generator Lazy Loading
def test_content_generator_lazy():
    print("Testing ContentGenerator lazy init...")
    # Unset API key to ensure it doesn't crash on init
    old_key = os.environ.get("OPENAI_API_KEY")
    if old_key:
        del os.environ["OPENAI_API_KEY"]
    
    try:
        from agents.content_generator import ContentGenerator
        # Init should NOT raise error even if key is missing/invalid
        gen = ContentGenerator()
        assert gen._llm is None
        print("✅ ContentGenerator initialized lazily.")
        
        # Accessing .llm might fail if no key, that's expected
    except Exception as e:
        print(f"❌ ContentGenerator init failed: {e}")
        traceback.print_exc()
        sys.exit(1)
    finally:
        if old_key:
            os.environ["OPENAI_API_KEY"] = old_key

if __name__ == "__main__":
    test_agent_tools_import()
    test_content_generator_lazy()
