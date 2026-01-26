"""
Tests for CLI fuzzy command matching.
"""
import unittest
from unittest.mock import MagicMock, patch
from app.cli import CLIAgent

class TestCLIFuzzy(unittest.TestCase):
    def setUp(self):
        with patch('app.cli.init_system_db'):
            with patch('app.cli.CLIContext._load_user'):
                self.agent = CLIAgent()
                # Mock console to check output
                self.agent.console = MagicMock()
                # We need to use late binding mock because console is a module-level object in cli.py
                # But self.agent uses it. Let's patch the local import in cli.py if possible or just replace it on info.
                from app import cli
                cli.console = MagicMock()
                self.mock_console = cli.console

    def test_fuzzy_match_projects(self):
        """Verify /projets suggests /projects"""
        # We call _handle_command directly
        self.agent._handle_command("/projets")
        
        # Check if console.print was called with the suggestion
        args, kwargs = self.mock_console.print.call_args
        self.assertIn("Did you mean [bold]/projects[/bold]?", args[0])

    def test_fuzzy_match_help(self):
        """Verify /hlep suggests /help"""
        self.agent._handle_command("/hlep")
        args, kwargs = self.mock_console.print.call_args
        self.assertIn("Did you mean [bold]/help[/bold]?", args[0])

    def test_no_match_for_garbage(self):
        """Verify completely unknown stuff doesn't suggest random things"""
        self.agent._handle_command("/asdfghjkl")
        args, kwargs = self.mock_console.print.call_args
        self.assertIn("Type /help for a list of commands.", args[0])
        self.assertNotIn("Did you mean", args[0])

if __name__ == "__main__":
    unittest.main()
