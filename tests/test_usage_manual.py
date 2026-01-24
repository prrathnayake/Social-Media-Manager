
import os
import shutil
import asyncio
import sys
# Ensure we load 'app' from the project root, not site-packages
sys.path.append(os.getcwd())

from app.usage import UsageGuard, UnitType, UserTier, QuotaExceededError
from app.db import ProjectDB

def test_usage_limits():
    print("Testing Usage Limits...")
    
    # Setup test env
    test_dir = "tests/artifacts/usage_test_proj"
    os.makedirs(test_dir, exist_ok=True)
    db_path = os.path.join(test_dir, "project.sqlite3")
    if os.path.exists(db_path): os.remove(db_path)
    
    # Initialize DB by connecting
    conn = ProjectDB(db_path).connect()
    # Explicitly create schema if needed (though connect() handles it)
    from app.db import SCHEMA
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close() # Close setup connection
    
    # PATCH SYSTEM DB PATH to use a temp file in test_dir
    test_system_db = os.path.join(test_dir, "system.sqlite3")
    import app.system_db
    orig_sys_path = app.system_db.SYSTEM_DB_PATH
    app.system_db.SYSTEM_DB_PATH = test_system_db
    from app.system_db import init_system_db, get_system_conn
    init_system_db()
    
    # Create user with credits
    sys_conn = get_system_conn()
    sys_conn.execute("INSERT OR REPLACE INTO users (id, username, tier, credit_balance) VALUES (?, ?, ?, ?)", 
                 ("test_user", "Test User", "free", 100.0))
    sys_conn.commit()
    sys_conn.close()
    
    # 1. Test Recording
    # Free tier: 100 credits. Image Job: 10 credits.
    guard = UsageGuard(test_dir, user_id="test_user", tier=UserTier.FREE)
    
    try:
        guard.check_limit(UnitType.IMAGE_JOB)
        guard.record_usage(UnitType.IMAGE_JOB) # -10 credits
        print("PASS: Allowed 1st Image Job")
    except QuotaExceededError:
        print("FAIL: Blocked 1st Image Job (Should allow 1)")

    # 2. Test Blocking 
    # Used 10. Balance 90.
    # Try to use 91 credits? Or enough jobs to exceed?
    # Let's try to use 9 more jobs (90 credits). Balance -> 0.
    for i in range(9):
        guard.record_usage(UnitType.IMAGE_JOB)
        
    # Balance should be 0.
    # Try 11th job.
    try:
        guard.check_limit(UnitType.IMAGE_JOB)
        print("FAIL: Allowed 11th Image Job")
    except QuotaExceededError as e:
        print(f"PASS: Blocked 11th Image Job: {e}")

    # 3. Test Status
    status = guard.get_status()
    # verify balance logic
    credits = status["credits"]
    
    if credits["balance"] == 0.0:
         print(f"PASS: Status correct. Balance: {credits['balance']}")
    else:
         print(f"FAIL: Status mismatch: {credits}")

    # Clean up
    conn.close() # Ensure setup connection is definitely closed (redundant but safe)
    
    # Restore System DB Path
    app.system_db.SYSTEM_DB_PATH = orig_sys_path
    
    # Force GC to release file handles
    import gc
    gc.collect() 
    
    def on_rm_error(func, path, exc_info):
        # Retry once on permission error
        import time, stat
        os.chmod(path, stat.S_IWRITE)
        try:
            time.sleep(0.5)
            func(path)
        except Exception:
            print(f"WARNING: Failed to cleanup {path}")

    if os.path.exists(test_dir): 
        shutil.rmtree(test_dir, onerror=on_rm_error)
        print("Cleanup completed.")

if __name__ == "__main__":
    test_usage_limits()
