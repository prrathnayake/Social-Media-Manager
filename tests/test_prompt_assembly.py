import unittest
from app.prompt_builder import build_messages

class TestPromptAssembly(unittest.TestCase):
    def test_assembly_order(self):
        # Build prompt
        messages = build_messages(
            pack="default",
            pinned_memories="Rule 1: Be polite.",
            retrieved_docs="RAG context here.",
            retrieved_memories="Memory context here.",
            recent_messages=[("user", "Hello"), ("assistant", "Hi")],
            user_input="How are you?"
        )
        
        # Check roles and content markers
        self.assertEqual(messages[0].type, "system")
        self.assertIn("# Role: Social Media Agent", messages[0].content) # CORE
        
        self.assertEqual(messages[1].type, "system")
        self.assertIn("# BEHAVIOR RULES", messages[1].content) # BEHAVIOR
        
        self.assertEqual(messages[2].type, "system")
        self.assertIn("# Solving Approach", messages[2].content) # ENVIRONMENT
        
        self.assertEqual(messages[3].type, "system")
        self.assertIn("# Tool Usage Policy", messages[3].content) # TOOLS
        
        self.assertEqual(messages[4].type, "system")
        self.assertIn("# RETRIEVED CONTEXT", messages[4].content) # CONTEXT
        
        self.assertEqual(messages[-1].type, "human")
        self.assertEqual(messages[-1].content, "How are you?") # INPUT

if __name__ == "__main__":
    unittest.main()
