"""
Quality Metrics for Live E2E Tests

Provides scoring and quality checks beyond behavior assertions.
"""
from typing import Dict, List, Any
from dataclasses import dataclass


@dataclass
class QualityMetrics:
    """Quality metrics for a scenario run."""
    # Brand adherence (0-1)
    brand_adherence_score: float = 0.0
    brand_adherence_reasons: List[str] = None
    
    # Prompt compactness
    tokens_per_call: Dict[str, int] = None
    controller_tokens_avg: float = 0.0
    prompt_bloat_warning: bool = False
    
    # Question friction
    questions_asked: int = 0
    turns_total: int = 0
    question_density: float = 0.0
    
    # Cost + Latency
    total_tokens_in: int = 0
    total_tokens_out: int = 0
    estimated_cost_usd: float = 0.0
    total_duration_ms: float = 0.0
    tool_latencies: Dict[str, float] = None
    
    def __post_init__(self):
        if self.brand_adherence_reasons is None:
            self.brand_adherence_reasons = []
        if self.tokens_per_call is None:
            self.tokens_per_call = {}
        if self.tool_latencies is None:
            self.tool_latencies = {}


# --- COST ESTIMATION ---
# Approximate costs per 1K tokens (adjust based on actual model pricing)
TOKEN_COSTS = {
    "t0": {"input": 0.0001, "output": 0.0002},  # Fast/cheap model
    "t1": {"input": 0.0005, "output": 0.001},   # Medium model
    "t2": {"input": 0.002, "output": 0.006},    # Premium model
}


def estimate_cost(tokens_in: int, tokens_out: int, model_tier: str = "t0") -> float:
    """Estimate cost in USD for a call."""
    costs = TOKEN_COSTS.get(model_tier, TOKEN_COSTS["t0"])
    return (tokens_in / 1000 * costs["input"]) + (tokens_out / 1000 * costs["output"])


# --- PROMPT BLOAT DETECTION ---
PROMPT_SIZE_LIMITS = {
    "controller": 2000,       # Controller should be compact
    "intent.clarify": 800,    # Clarifier should be minimal
    "tool.vision.analyze": 500,
    "tool.search.summarize": 1500,
    "hooks.generate": 4000,   # Generation can be larger
}


def check_prompt_bloat(call_id: str, token_count: int) -> bool:
    """Check if prompt exceeds expected size."""
    limit = PROMPT_SIZE_LIMITS.get(call_id, 3000)
    return token_count > limit


# --- QUESTION FRICTION ---
def calculate_question_density(questions: int, turns: int) -> float:
    """Calculate questions per turn ratio."""
    if turns == 0:
        return 0.0
    return questions / turns


# --- TRACE INVARIANTS ---
@dataclass
class TraceInvariants:
    """Expected trace behavior for a scenario."""
    must_visit_nodes: List[str] = None
    must_not_visit_nodes: List[str] = None
    max_node_visits: Dict[str, int] = None
    
    def __post_init__(self):
        if self.must_visit_nodes is None:
            self.must_visit_nodes = []
        if self.must_not_visit_nodes is None:
            self.must_not_visit_nodes = []
        if self.max_node_visits is None:
            self.max_node_visits = {}


def check_trace_invariants(invariants: TraceInvariants, 
                           visited_nodes: List[str]) -> List[str]:
    """Check trace invariants and return list of violations."""
    violations = []
    
    # Count visits
    visit_counts = {}
    for node in visited_nodes:
        visit_counts[node] = visit_counts.get(node, 0) + 1
    
    # Must visit
    for node in invariants.must_visit_nodes:
        if node not in visit_counts:
            violations.append(f"Required node not visited: {node}")
    
    # Must not visit
    for node in invariants.must_not_visit_nodes:
        if node in visit_counts:
            violations.append(f"Forbidden node visited: {node} ({visit_counts[node]}x)")
    
    # Max visits
    for node, max_count in invariants.max_node_visits.items():
        actual = visit_counts.get(node, 0)
        if actual > max_count:
            violations.append(f"Node {node} visited {actual}x (max: {max_count})")
    
    return violations


# --- GATEWAY ENFORCEMENT ---
REQUIRED_LLM_CALL_FIELDS = ["call_id", "policy_id", "prompt_hash"]


def check_llm_call_compliance(event_data: Dict) -> List[str]:
    """Check if LLM call event has required fields."""
    violations = []
    for field in REQUIRED_LLM_CALL_FIELDS:
        if field not in event_data or not event_data[field]:
            violations.append(f"LLM call missing required field: {field}")
    return violations


def aggregate_quality_metrics(events: List[Dict], start_time: float = None) -> QualityMetrics:
    """Aggregate quality metrics from telemetry events."""
    metrics = QualityMetrics()
    
    tokens_by_call = {}
    tool_latencies = {}
    
    for event in events:
        event_type = event.get("event_type", "")
        data = event.get("data", {})
        duration = event.get("duration_ms", 0)
        
        if event_type == "llm_call_finished":
            call_id = data.get("call_id", "unknown")
            tokens_in = data.get("tokens_in", 0)
            tokens_out = data.get("tokens_out", 0)
            
            metrics.total_tokens_in += tokens_in
            metrics.total_tokens_out += tokens_out
            
            tokens_by_call[call_id] = tokens_by_call.get(call_id, 0) + tokens_in
            
            # Check bloat
            if check_prompt_bloat(call_id, tokens_in):
                metrics.prompt_bloat_warning = True
                
        elif event_type == "tool_call_finished":
            tool_name = data.get("tool", "unknown")
            tool_latencies[tool_name] = duration or 0
            metrics.total_duration_ms += duration or 0
            
        elif event_type == "clarification_asked":
            metrics.questions_asked += 1
            
        elif event_type == "user_message":
            metrics.turns_total += 1
    
    # Aggregates
    metrics.tokens_per_call = tokens_by_call
    metrics.tool_latencies = tool_latencies
    
    controller_tokens = [v for k, v in tokens_by_call.items() if "controller" in k]
    if controller_tokens:
        metrics.controller_tokens_avg = sum(controller_tokens) / len(controller_tokens)
    
    metrics.question_density = calculate_question_density(
        metrics.questions_asked, metrics.turns_total
    )
    
    # Cost estimate
    metrics.estimated_cost_usd = estimate_cost(
        metrics.total_tokens_in, metrics.total_tokens_out, "t0"
    )
    
    return metrics
