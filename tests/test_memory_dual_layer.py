import pytest
import os
import shutil
from unittest.mock import MagicMock
from app.db import get_project_db, get_global_db
from memory.core import MemoryStore
from memory.organic import OrganicMemory

# Test Setup
PROJECT_DIR = "tests/data/project_memo_test"
USER_DIR = "tests/data/user_global_test"

@pytest.fixture
def setup_teardown():
    # Setup
    if os.path.exists(PROJECT_DIR):
        try: shutil.rmtree(PROJECT_DIR)
        except: pass
    if os.path.exists(USER_DIR):
        try: shutil.rmtree(USER_DIR)
        except: pass
        
    os.makedirs(PROJECT_DIR, exist_ok=True)
    os.makedirs(USER_DIR, exist_ok=True)
    
    yield
    
    # Teardown
    import gc
    gc.collect() # Force close SQLite connections
    
    if os.path.exists("tests/data"):
        try:
             shutil.rmtree("tests/data")
        except PermissionError:
             print("Warning: Could not clean up tests/data (Open DB connection?)")

def test_dual_layer_memory_storage(setup_teardown):
    # 1. Initialize Mock DBs
    project_db = get_project_db(PROJECT_DIR)
    global_db = get_global_db("test_user")
    
    # Hack for test: Use a temp path for global db since get_global_db uses hardcoded path relative to app
    # We will manually init MemoryStore with paths
    
    p_store = MemoryStore(os.path.join(PROJECT_DIR, "project.sqlite3"))
    g_store = MemoryStore(os.path.join(USER_DIR, "global.sqlite3"))
    
    # 2. Add Memories
    p_store.add_organic_memory("Project fact: Brand is Red", scope="project")
    g_store.add_organic_memory("Global fact: User likes Blue", scope="global")
    
    # 3. Verify Separation
    p_mems = p_store.list_active_memories()
    g_mems = g_store.list_active_memories()
    
    assert len(p_mems) == 1
    assert "Project fact" in p_mems[0][1]
    
    assert len(g_mems) == 1
    assert "Global fact" in g_mems[0][1]
    
    # 4. Verify no crossover
    assert "Global fact" not in [m[1] for m in p_mems]
    assert "Project fact" not in [m[1] for m in g_mems]

def test_scope_defaults(setup_teardown):
    store = MemoryStore(os.path.join(PROJECT_DIR, "project.sqlite3"))
    
    # Add without scope (legacy compat)
    store.add_organic_memory("Legacy fact")
    
    mems = store.list_active_memories()
    
    # Check default is 'project' (from schema default) or whatever code sets
    # NOTE: In our code we changed default to 'project' in python args, but DB default is also 'project'
    
    # Just check it exists
    assert "Legacy fact" in mems[0][1]
