"""
Verification Test for Strict Auth (Phase 12)
"""
import pytest
import os
import sqlite3
from unittest.mock import MagicMock, patch
from app.repositories import ProjectManager
from app.cli import CLIAgent

# Temporary DB for testing
TEST_DB_PATH = ":memory:"

class ProxyConn:
    """Wrapper to prevent closing the in-memory DB."""
    def __init__(self, real_conn):
        self._conn = real_conn
    
    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass # No-op
        
    def execute(self, *args, **kwargs):
        return self._conn.execute(*args, **kwargs)
        
    def commit(self):
        return self._conn.commit()

def test_create_registers_ownership():
    """Verify create_project saves owner_id"""
    with patch("app.system_db.get_system_conn") as mock_conn_getter:
        real_db = sqlite3.connect(":memory:")
        real_db.execute("CREATE TABLE projects (id TEXT, owner_id TEXT)")
        
        # Use proxy
        mock_conn_getter.return_value = ProxyConn(real_db)
        
        # Create Project
        with patch("os.makedirs"):
            ProjectManager.create_project("test_proj_1", "user_A")
            
        # Verify DB (via real_db handle which is still open)
        cur = real_db.execute("SELECT owner_id FROM projects WHERE id='test_proj_1'")
        row = cur.fetchone()
        assert row is not None
        assert row[0] == "user_A"

def test_access_check_strict():
    """Verify check_access denies strangers"""
    with patch("app.system_db.get_system_conn") as mock_conn_getter:
        real_db = sqlite3.connect(":memory:")
        real_db.execute("CREATE TABLE projects (id TEXT, owner_id TEXT)")
        real_db.execute("INSERT INTO projects VALUES ('p1', 'user_A')")
        
        mock_conn_getter.return_value = ProxyConn(real_db)
        
        # User A -> Allowed
        assert ProjectManager.check_access("p1", "user_A") is True
        
        # User B -> Denied
        assert ProjectManager.check_access("p1", "user_B") is False
        
def test_auto_claim_legacy():
    """Verify existing folders not in DB are claimed"""
    with patch("app.system_db.get_system_conn") as mock_conn_getter:
        real_db = sqlite3.connect(":memory:")
        real_db.execute("CREATE TABLE projects (id TEXT, owner_id TEXT)")
        
        mock_conn_getter.return_value = ProxyConn(real_db)
        
        # Mock FS existence
        with patch("os.path.exists", return_value=True):
            with patch("os.path.isdir", return_value=True):
                # Access "legacy_proj" as "user_B"
                result = ProjectManager.check_access("legacy_proj", "user_B")
                
                assert result is True
                
                # Check DB was updated
                cur = real_db.execute("SELECT owner_id FROM projects WHERE id='legacy_proj'")
                row = cur.fetchone()
                assert row[0] == "user_B"
        


def test_cli_integration():
    """Verify CLI flow respects auth"""
    # We patch ProjectManager directly to simplify
    with patch("app.cli.ProjectManager") as MockPM:
        # Patch global console
        with patch("app.cli.console") as mock_console:
            agent = CLIAgent()
            agent.ctx.user_id = "user_me"
            
            # Scenario 1: Access Denied
            MockPM.check_access.return_value = False
            MockPM.get_project_path.return_value = "/tmp/exists"
            with patch("os.path.exists", return_value=True):
                agent.cmd_project(["locked_proj"])
                
                # Should print error
                args = str(mock_console.print.call_args)
                assert "Access Denied" in args
                
            # Scenario 2: Switch Allowed
            MockPM.check_access.return_value = True
            agent.cmd_project(["my_proj"])
            assert agent.ctx.project == "my_proj"
            
            # Scenario 3: Create New
            MockPM.check_access.return_value = False
            with patch("os.path.exists", return_value=False): # Doesn't exist
                agent.cmd_project(["new_proj"])
                
                # verify create called
                MockPM.create_project.assert_called_with("new_proj", "user_me")
                assert agent.ctx.project == "new_proj"

if __name__ == "__main__":
    import sys
    sys.exit(pytest.main(["-v", __file__]))
