import unittest
import os
import shutil
import tempfile
import sqlite3
import datetime
from unittest.mock import MagicMock, patch
from app.auth import AuthManager
from app.usage import UsageGuard, UnitType, QuotaExceededError
from app.system_db import init_system_db, get_system_conn
from app.pricing import get_plan_config

class TestCreditSystem(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "system_test_credits.sqlite3")
        
        # Patch system_db path
        import app.system_db
        self.orig_path = app.system_db.SYSTEM_DB_PATH
        app.system_db.SYSTEM_DB_PATH = self.db_path
        
        init_system_db()
        
        # Register a test user
        self.user_id = AuthManager.register_user("dave", "pass", "free")
        # Free plan = 100 credits
        
    def tearDown(self):
        import app.system_db
        app.system_db.SYSTEM_DB_PATH = self.orig_path
        shutil.rmtree(self.test_dir, ignore_errors=True)
        
    def test_credit_deduction(self):
        guard = UsageGuard(user_id=self.user_id, tier="free")
        
        # Check initial Balance
        status = guard.get_status()
        self.assertEqual(status["credits"]["balance"], 100.0)
        
        # Deduct 10
        guard.check_limit(UnitType.IMAGE_JOB, cost=10.0)
        guard.record_usage(UnitType.IMAGE_JOB, cost=10.0)
        
        # Check Balance
        status = guard.get_status()
        self.assertEqual(status["credits"]["balance"], 90.0)
        
    def test_insufficient_credits(self):
        guard = UsageGuard(user_id=self.user_id, tier="free")
        
        # Try to use 101 credits (Balance 100)
        with self.assertRaises(QuotaExceededError):
            guard.check_limit(UnitType.RESEARCH_RUN, cost=101.0)
            
    def test_monthly_renewal_logic(self):
        guard = UsageGuard(user_id=self.user_id, tier="free")
        
        # 1. Use some credits
        guard.record_usage(UnitType.CHAT_TURN, cost=50.0) # Bal 50
        
        # 2. Simulate time travel: 31 days forward
        conn = get_system_conn()
        past_date = datetime.datetime.now() - datetime.timedelta(days=31)
        past_str = past_date.strftime("%Y-%m-%d %H:%M:%S")
        
        conn.execute("UPDATE users SET last_renewal_date = ? WHERE id = ?", (past_str, self.user_id))
        conn.commit()
        conn.close()
        
        # 3. Check Limit (should trigger renewal)
        guard.check_limit(UnitType.CHAT_TURN, cost=1.0)
        
        # 4. Verify Refill
        status = guard.get_status()
        # Should be refilled to plan limit (100)
        self.assertEqual(status["credits"]["balance"], 100.0)
        
        # Verify renewal date updated
        # We can't easily check 'roughly now', but it shouldn't be 'past_date'
        self.assertNotEqual(status["credits"]["last_renewal"], past_str)

if __name__ == "__main__":
    unittest.main()
