"""
Verification for Model Routing, Policy, and Budgets.
"""
import pytest
from unittest.mock import MagicMock
from app.model_policy import ModelPolicy, LLMTier, ROUTING_TABLE
from app.llms import ModelRouter, LLMs
from app.config import settings

@pytest.fixture
def mock_llms():
    t0 = MagicMock()
    t0.name = "T0_Model"
    t1 = MagicMock()
    t1.name = "T1_Model"
    t2 = MagicMock()
    t2.name = "T2_Model"
    return LLMs(t0=t0, t1=t1, t2=t2)

def test_routing_table_resolution():
    """Verify regex patterns map to correct tiers."""
    # T0 (Controller/Guard)
    assert ModelPolicy.get_tier("controller.main") == LLMTier.T0
    assert ModelPolicy.get_tier("guard.safety") == LLMTier.T0
    assert ModelPolicy.get_tier("memory.extract") == LLMTier.T0
    assert ModelPolicy.get_tier("router.gateway") == LLMTier.T0
    
    # T1 (Generation/Standard)
    assert ModelPolicy.get_tier("generate.content") == LLMTier.T1
    assert ModelPolicy.get_tier("agent.system") == LLMTier.T1
    assert ModelPolicy.get_tier("run_tools") == LLMTier.T1
    assert ModelPolicy.get_tier("hooks.generate") == LLMTier.T1
    
    # T2 (Strategy/High Value)
    assert ModelPolicy.get_tier("strategy.brand_voice") == LLMTier.T2
    assert ModelPolicy.get_tier("campaign.plan") == LLMTier.T2
    assert ModelPolicy.get_tier("publish.check") == LLMTier.T2
    
    # Default Fallback
    assert ModelPolicy.get_tier("unknown.call_id") == LLMTier.T1

def test_budget_enforcement(mock_llms):
    """Verify strong model budget limits trigger downgrade."""
    router = ModelRouter(mock_llms)
    
    # Set tight limits via config mock or direct injection implies reliance on settings
    # We will mock settings.max_strong_calls_per_turn in the test if possible,
    # or just rely on router's internal state logic if we can access it.
    
    # Assuming default is 1 call per turn from our recent config update
    settings.max_strong_calls_per_turn = 2 
    
    # 1. First Call (Allowed)
    model = router.select_model("strategy.test")
    assert model == mock_llms.t2
    assert router.strong_calls_this_turn == 1
    
    # 2. Second Call (Allowed)
    model = router.select_model("strategy.test")
    assert model == mock_llms.t2
    assert router.strong_calls_this_turn == 2
    
    # 3. Third Call (Blocked -> Downgrade to T1)
    model = router.select_model("strategy.test")
    assert model == mock_llms.t1 # Downgraded
    assert router.strong_calls_this_turn == 2 # Count shouldn't increase for blocked calls
    
def test_caching_policy():
    """Verify only T0 is cached."""
    assert ModelPolicy.should_cache(LLMTier.T0) is True
    assert ModelPolicy.should_cache(LLMTier.T1) is False
    assert ModelPolicy.should_cache(LLMTier.T2) is False

def test_contract_retrieval():
    assert ModelPolicy.get_contract("controller.decide") == "json"
    assert ModelPolicy.get_contract("router.route") == "json"
    assert ModelPolicy.get_contract("generate.post") is None
