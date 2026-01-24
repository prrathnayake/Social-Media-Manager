"""
Pricing & Plan Configuration
Central source of truth for credit costs and tier limits.
"""
from dataclasses import dataclass
from enum import Enum

class UserTier(Enum):
    FREE = "free"
    PRO = "pro"
    TEAM = "team"

@dataclass
class PlanConfig:
    name: str
    monthly_credits: float
    max_projects: int

# plan_limits keys map to UserTier values
PLAN_LIMITS = {
    UserTier.FREE: PlanConfig(name="Free Tier", monthly_credits=100.0, max_projects=3),
    UserTier.PRO: PlanConfig(name="Pro Tier", monthly_credits=5000.0, max_projects=20),
    UserTier.TEAM: PlanConfig(name="Team Tier", monthly_credits=20000.0, max_projects=100)
}

class UnitCost(Enum):
    """Cost in credits for each operation"""
    CHAT_TURN = 1.0         # Standard text generation
    RESEARCH_RUN = 5.0      # Web search + synthesized report
    IMAGE_JOB = 10.0        # Image generation
    COMPONENT_GEN = 2.0     # UI Component generation
    UTILITY_CALL = 0.5      # Internal routing/classification
    FILE_OP = 1.0           # File read/write/list
    PDF_EXTRACT = 3.0       # PDF logical extraction
    IMAGE_CONVERT = 1.0     # Image format conversion

def get_plan_config(tier_str: str) -> PlanConfig:
    """Retrieve plan config by tier string (e.g. 'free'). Defaults to FREE."""
    try:
        tier = UserTier(tier_str.lower())
    except ValueError:
        tier = UserTier.FREE
    return PLAN_LIMITS.get(tier, PLAN_LIMITS[UserTier.FREE])
