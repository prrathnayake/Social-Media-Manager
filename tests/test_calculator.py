
import unittest
from app.tools.core import calc

class TestCalculator(unittest.TestCase):
    def test_basic_arithmetic(self):
        self.assertEqual(calc.func("2 + 2"), "4")
        self.assertEqual(calc.func("10 - 4"), "6")
        self.assertEqual(calc.func("3 * 5"), "15")
        self.assertEqual(calc.func("20 / 4"), "5.0")
        
    def test_complex_expressions(self):
        self.assertEqual(calc.func("2 + 3 * 4"), "14")
        self.assertEqual(calc.func("(2 + 3) * 4"), "20")
        
    def test_division_by_zero(self):
        result = calc.func("10 / 0")
        self.assertIn("Error: Division by zero", result)
        
    def test_security_injection(self):
        # These should all fail safely
        self.assertIn("Error", calc.func("__import__('os').system('ls')"))
        self.assertIn("Error", calc.func("open('file').read()"))
        self.assertIn("Error", calc.func("eval('2+2')"))
        
    def test_invalid_syntax(self):
        self.assertIn("Error", calc.func("2 + * 4"))
        self.assertIn("Error", calc.func("hello world"))

if __name__ == '__main__':
    unittest.main()
