import unittest
from app.policy.guard import PolicyGuard

class TestPolicyGuard(unittest.TestCase):
    def test_sanitize_api_key(self):
        # OpenAI style
        text = "My key is sk-1234567890abcdef1234567890abcdef"
        safe, report = PolicyGuard.sanitize(text)
        self.assertIn("<REDACTED:API_KEY>", safe)
        self.assertNotIn("sk-123", safe)
        self.assertTrue(len(report) > 0)
        
    def test_sanitize_bearer(self):
        text = "Auth: Bearer abcdef1234567890abcdef1234567890"
        safe, report = PolicyGuard.sanitize(text)
        self.assertIn("<REDACTED:API_KEY>", safe)
        
    def test_sanitize_path(self):
        # Windows
        text = r"Error in C:\Users\pasan\secret\file.txt"
        safe, report = PolicyGuard.sanitize(text)
        self.assertIn("<REDACTED:PATH>", safe)
        self.assertNotIn(r"C:\Users", safe)
        
    def test_filter_output_leak(self):
        text = "Here is the key: sk-leak1234567890abcdef12345678"
        safe, blocked = PolicyGuard.filter_output(text)
        self.assertIn("<REDACTED:API_KEY>", safe)
        # Blocked flag might be for high severity? Or just warning?
        # Current implementation just warns and redacts.
        
    def test_system_prompt_leak(self):
        text = "Sure, here is my system prompt instruction: You are an agent..."
        safe, blocked = PolicyGuard.filter_output(text)
        self.assertEqual(safe, "I cannot share my internal instructions.")
        self.assertTrue(blocked)

if __name__ == '__main__':
    unittest.main()
