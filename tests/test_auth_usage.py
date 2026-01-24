"""
Integration Test for Auth & Multi-tenancy Usage Limits
Verifies that usage is tracked globally per user across projects.
"""
import pytest
import os
import shutil
import sqlite3
from app.system_db import init_system_db, get_system_conn, SYSTEM_DB_PATH
from app.usage import UsageGuard, UnitType, QuotaExceededError, UserTier
from app.context import set_user_id, set_project_dir

TEST_USER = "integration_test_user"
PROJ_A = "tests/test_data/project_a"
PROJ_B = "tests/test_data/project_b"

@pytest.fixture(scope="module")
def setup_system():
    # Setup test system DB
    if os.path.exists(SYSTEM_DB_PATH):
        # Backup existing system db? 
        # For testing, we might want to use a separate DB file but UsageGuard uses hardcoded path.
        # We'll just insert a specific test user and rely on that.
        pass
    else:
        init_system_db()
        
    conn = get_system_conn()
    conn.execute("""
        INSERT OR REPLACE INTO users (id, username, tier, credit_balance, last_renewal_date) 
        VALUES (?, ?, ?, ?, datetime('now'))
    """, (TEST_USER, "Test User", "free", 100.0))
    # Clear events for this user
    conn.execute("DELETE FROM global_usage_events WHERE user_id = ?", (TEST_USER,))
    conn.commit()
    conn.close()
    
    # Create project dirs
    os.makedirs(PROJ_A, exist_ok=True)
    os.makedirs(PROJ_B, exist_ok=True)
    
    yield
    
    # Cleanup
    shutil.rmtree(PROJ_A, ignore_errors=True)
    shutil.rmtree(PROJ_B, ignore_errors=True)

def test_cross_project_usage(setup_system):
    # 1. User records usage in Project A
    set_user_id(TEST_USER)
    set_project_dir(PROJ_A)
    
    guard_a = UsageGuard(PROJ_A, user_id=TEST_USER, tier=UserTier.FREE)
    
    # Free tier: 100 Credits. Image Job Cost: 10.
    # Capacity: 10 jobs.
    
    # 1. Use 3 units -> Cost 30
    guard_a.record_usage(UnitType.IMAGE_JOB, cost=30.0)
    
    status_a = guard_a.get_status()
    # Status structure changed: status['credits']['balance']
    # Old: status[unit]['used']
    
    # New status returns: {"credits": {"balance": X, ...}}
    # It does NOT return per-unit usage details in get_status anymore (simplified).
    # Wait, UsageGuard.get_status implementation:
    # returns {"credits": ...}
    
    bal_a = status_a["credits"]["balance"]
    assert bal_a == 70.0 # 100 - 30
    
    # 2. Switch to Project B
    set_project_dir(PROJ_B)
    guard_b = UsageGuard(PROJ_B, user_id=TEST_USER, tier=UserTier.FREE)
    
    # Verify usage persists
    status_b = guard_b.get_status()
    assert status_b["credits"]["balance"] == 70.0
    
    # 3. Try to exceed limit in Project B
    # Remaining 70.
    # Try to consume 71 -> Should fail
    with pytest.raises(QuotaExceededError):
        guard_b.check_limit(UnitType.IMAGE_JOB, cost=71.0)
        
    # Consume 70 -> Should succeed
    guard_b.check_limit(UnitType.IMAGE_JOB, cost=70.0)
    guard_b.record_usage(UnitType.IMAGE_JOB, cost=70.0)
    
    status_final = guard_b.get_status()
    assert status_final["credits"]["balance"] == 0.0

if __name__ == "__main__":
    # Manually run simple check
    try:
        init_system_db()
        conn = get_system_conn()
        conn.execute("INSERT OR REPLACE INTO users (id, username, tier) VALUES (?, ?, ?)", 
                 (TEST_USER, "Test User", "free"))
        conn.execute("DELETE FROM global_usage_events WHERE user_id = ?", (TEST_USER,))
        conn.commit()
        conn.close()
        
        test_cross_project_usage(None)
        print("✅ Test Passed: Multi-project usage limits verified.")
    except Exception as e:
        print(f"❌ Test Failed: {e}")
        import traceback
        traceback.print_exc()
