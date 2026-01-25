import os
import shutil
import tempfile
import pytest
from datetime import datetime, timedelta
from app.config import settings
from agents.scheduler import Scheduler
from app.prompt_compiler import builder, PromptSpec
from app.security import safe_join, jail_path

class TestSecurityHardening:
    
    @pytest.fixture
    def temp_dirs(self):
        root = tempfile.mkdtemp()
        proj_a = os.path.join(root, "project_a")
        proj_b = os.path.join(root, "project_b")
        os.makedirs(proj_a)
        os.makedirs(proj_b)
        yield root, proj_a, proj_b
        shutil.rmtree(root)

    def test_scheduler_isolation(self, temp_dirs):
        root, proj_a, proj_b = temp_dirs
        
        # Initialize scheduler (stateless now regarding file path)
        sched = Scheduler()
        
        # Schedule for Project A
        time_a = datetime.now() + timedelta(hours=1)
        sched.schedule_post("Post A", time_a, project_dir=proj_a)
        
        # Schedule for Project B
        time_b = datetime.now() + timedelta(hours=2)
        sched.schedule_post("Post B", time_b, project_dir=proj_b)
        
        # Verify separate files
        file_a = os.path.join(proj_a, "schedule.json")
        file_b = os.path.join(proj_b, "schedule.json")
        
        assert os.path.exists(file_a)
        assert os.path.exists(file_b)
        
        # Check content
        import json
        with open(file_a) as f:
            data_a = json.load(f)
            assert len(data_a) == 1
            assert data_a[0]["content"] == "Post A"
            
        with open(file_b) as f:
            data_b = json.load(f)
            assert len(data_b) == 1
            assert data_b[0]["content"] == "Post B"

    def test_privacy_redaction(self, monkeypatch):
        # 1. Enable privacy mode
        monkeypatch.setattr(settings, "privacy_mode", True)
        
        # 2. Register a dummy prompt spec
        test_id = "test.privacy"
        builder.registry.register(PromptSpec(
            call_id=test_id,
            blocks=[], # Empty blocks, we will mock render output or just use empty
            defaults={"text": "SECRET"}
        ))
        
        # Mock _load_block to return simple text
        monkeypatch.setattr(builder, "_load_block", lambda p, v: "User secret: {{text}}")
        # Spec has block list, let's inject one
        builder.registry.get(test_id).blocks = ["dummy_block"]
        
        # 3. Build (trigger logging)
        result = builder.build(test_id, {"text": "SECRET_VALUE"})
        
        # 4. Check log file
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        log_file = os.path.join(root_dir, "data", "prompts.log")
        
        assert os.path.exists(log_file)
        
        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
            # We expect the latest entry to have REDACTED
            # Since we append, look for the unique call_id
            
            # Find the block for this timestamp/call_id
            assert "[CONTENT REDACTED DUE TO PRIVACY_MODE]" in content
            assert "User secret: SECRET_VALUE" not in content # Should NOT be in log
            
        # Verify return value is NOT redacted
        assert "User secret: SECRET_VALUE" in result["final_prompt"]

    def test_safe_join_strictness(self):
        root = os.path.abspath("data")
        
        # 1. Normal case
        assert safe_join(root, "file.txt") == os.path.join(root, "file.txt")
        
        # 2. Traversal attempt
        try:
            safe_join(root, "../secret.txt")
            assert False, "Should have raised ValueError"
        except ValueError:
            pass
            
        # 3. Absolute path attempt (should be jailed)
        # On Windows, absolute path might be on same drive.
        # safe_join logic we implemented strips root anchor.
        # e.g. C:/Windows -> data/Windows if we stripped correctly.
        # Or raises ValueError if it resolves outside.
        
        # Let's test checking logic
        try:
            # If we pass an absolute path that is outside root
            outside = "C:\\Windows\\System32" if os.name == 'nt' else "/etc/passwd"
            # It should fail or be safely re-routed inside root (depending on implementation choice)
            # Our impl: strips anchor, so it becomes ROOT/Windows/System32. This is SAFE (inside root).
            # But let's verify it doesn't return the original absolute path.
            result = safe_join(root, outside)
            assert result.startswith(root)
            assert result != outside
        except ValueError:
            # If it raises because commonpath fails (e.g. drive letter mismatch handled via exception), that's also safe.
            pass

if __name__ == "__main__":
    # Manually run if executed as script
    t = TestSecurityHardening()
    # verify via pytest
    print("Run with pytest")
