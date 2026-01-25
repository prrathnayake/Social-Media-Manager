import unittest
from app.prompt_compiler import builder, PromptSpec
from app.context import ContextPolicy
from app.guards import is_approval, is_assumption, validate_memory_candidate

class TestPolicyCoverage(unittest.TestCase):
    """
    Enumerate all registered PromptSpec.call_id and assert:
    - has context_policy
    - has model tier configured
    """
    
    def test_all_specs_have_policy_or_explicit_skip(self):
        """Every registered spec should have a context_policy or be explicitly skipped."""
        # Specs that are allowed to skip policy (legacy or special cases)
        POLICY_EXEMPT = {"hooks.generate", "pipeline.inspiration_gate", "pipeline.synthesize", 
                         "pipeline.patterns", "pipeline.qa", "pipeline.rating", 
                         "memory.extract", "memory.summarize", "agent.system",
                         "test.social_gen"}  # Test fixture spec
        
        for call_id, spec in builder.registry._specs.items():
            if call_id in POLICY_EXEMPT:
                continue
            self.assertIsNotNone(
                spec.context_policy, 
                f"Spec '{call_id}' missing context_policy"
            )

    def test_all_specs_have_model_role(self):
        """Every registered spec must have model_role defined."""
        for call_id, spec in builder.registry._specs.items():
            self.assertIn(
                spec.model_role, 
                ["main", "utility", "content_gen"],
                f"Spec '{call_id}' has invalid model_role: {spec.model_role}"
            )


class TestApprovalSignals(unittest.TestCase):
    """Test centralized is_approval() function."""
    
    def test_short_confirmations(self):
        self.assertTrue(is_approval("yes"))
        self.assertTrue(is_approval("ok go ahead"))
        self.assertTrue(is_approval("proceed"))
        self.assertTrue(is_approval("Instagram"))
        
    def test_long_text_not_approval(self):
        self.assertFalse(is_approval("This is a long message about my brand strategy"))
        self.assertFalse(is_approval("I want to create a post about dogs for my business"))


class TestMemoryGuards(unittest.TestCase):
    """Test memory validation guards."""
    
    def test_assumption_rejection(self):
        self.assertTrue(is_assumption("I assumed you meant blue"))
        self.assertTrue(is_assumption("Guessing that you want Instagram"))
        self.assertFalse(is_assumption("User prefers blue color schemes"))
        
    def test_validate_memory_candidate(self):
        valid, reason = validate_memory_candidate("User likes blue colors")
        self.assertTrue(valid)
        
        valid, reason = validate_memory_candidate("I assumed they meant Instagram")
        self.assertFalse(valid)
        self.assertIn("assumption", reason.lower())
        
        valid, reason = validate_memory_candidate("hi")
        self.assertFalse(valid)


if __name__ == '__main__':
    unittest.main()
