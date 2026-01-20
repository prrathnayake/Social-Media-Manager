import unittest
import os
import json
import shutil
from app.security import SecurityLogger
from unittest.mock import patch, MagicMock

class TestAuditLogging(unittest.TestCase):
    def setUp(self):
        self.log_file = "logs/test_audit.jsonl"
        self.logger = SecurityLogger(self.log_file)
        # Clear log
        if os.path.exists(self.log_file):
            os.remove(self.log_file)

    def tearDown(self):
        if os.path.exists(self.log_file):
            os.remove(self.log_file)

    def test_log_creation(self):
        self.logger.log_event("TEST", details={"foo": "bar"})
        self.assertTrue(os.path.exists(self.log_file))
        
        with open(self.log_file, "r") as f:
            line = f.readline()
            data = json.loads(line)
            self.assertEqual(data["event_type"], "TEST")
            self.assertEqual(data["details"]["foo"], "bar")
            self.assertIn("timestamp", data)

    def test_scrubbing(self):
        self.logger.log_event("SENSITIVE", details={
            "api_key": "sk-123456",
            "db_password": "secret_pass",
            "public_info": "safe"
        })
        
        with open(self.log_file, "r") as f:
            data = json.loads(f.readline())
            self.assertEqual(data["details"]["api_key"], "***REDACTED***")
            self.assertEqual(data["details"]["db_password"], "***REDACTED***")
            self.assertEqual(data["details"]["public_info"], "safe")

if __name__ == '__main__':
    unittest.main()
