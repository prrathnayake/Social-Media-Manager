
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
    
    # 1. Test Recording
    guard = UsageGuard(test_dir, user_id="test_user", tier=UserTier.FREE)
    
    try:
        guard.check_limit(UnitType.IMAGE_JOB)
        guard.record_usage(UnitType.IMAGE_JOB)
        print("PASS: Allowed 1st Image Job")
    except QuotaExceededError:
        print("FAIL: Blocked 1st Image Job (Should allow 1)")

    # 2. Test Blocking (Free tier limit is 5, used 5. Next check 5 > limit?)
    # Wait, simple sum check. 
    # Used: 5. 
    # Check Limit(Image Job): Cost 5.
    # used + cost = 10 > 5 -> Blocked.
    
    try:
        guard.check_limit(UnitType.IMAGE_JOB)
        print("FAIL: Allowed 2nd Image Job")
    except QuotaExceededError as e:
        print(f"PASS: Blocked 2nd Image Job: {e}")

    # 3. Test Status
    status = guard.get_status()
    img_stat = status["image_job"]
    
    # Used should be 5.0, Limit 5, Remaining 0
    if img_stat["used"] == 5.0 and img_stat["remaining"] == 0:
         print(f"PASS: Status correct. Used: {img_stat['used']}, Remaining: {img_stat['remaining']}")
    else:
         print(f"FAIL: Status mismatch: {img_stat}")

    # Clean up
    conn.close() # Ensure setup connection is definitely closed (redundant but safe)
    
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
