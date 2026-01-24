
from unittest.mock import patch
import unittest

@patch("sys.version")
@patch("os.name")
def test_order(mock_os, mock_sys):
    print(f"Arg1 (mock_os): {mock_os._mock_name if hasattr(mock_os, '_mock_name') else 'Mock'}")
    print(f"Arg2 (mock_sys): {mock_sys._mock_name if hasattr(mock_sys, '_mock_name') else 'Mock'}")
    # We can infer from behavior or just names if properly assigned, 
    # but mocks don't have inherent names unless set?
    # Actually, patch creates a MagicMock.
    pass

class TestOrder(unittest.TestCase):
    @patch("sys.version") # A
    @patch("os.name")     # B
    def test_method(self, mock_os_name, mock_sys_ver):
        print(f"Method Arg1: {mock_os_name} (Should be os.name?)")
        print(f"Method Arg2: {mock_sys_ver} (Should be sys.version?)")
        
        # Verify identity
        # If order is A, B -> args A, B
        # Wait, usually it is:
        # Extra arguments are passed in order patches are applied.
        # Decorators are applied Bottom-Up.
        # @A
        # @B
        # def f():
        # f = A(B(f))
        # B applied first. A applied second.
        # If B injects first, then A injects.
        # Wrapper A calls Wrapper B.
        # Wrapper A passes mock_A.
        # Wrapper B calls f(mock_B, mock_A) ??
        pass

if __name__ == "__main__":
    # We can't really print inside test execution easily without failing
    # I'll just rely on logic documentation or trial.
    pass
