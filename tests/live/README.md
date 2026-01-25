# Tests Live - E2E Scenario Testing

This directory contains the live E2E testing infrastructure, now moved inside the main `tests/` folder.

## Usage

```bash
# Run a single scenario
python tests/live/runner.py --scenario logo_zyvrix_delegated

# Run smoke suite (fast)
python tests/live/runner.py --suite smoke

# Run full suite (complete)
python tests/live/runner.py --suite full

# Mock mode (no real LLM calls)
python tests/live/runner.py --scenario simple_approval --mock
```

## Structure

```
tests/live/
├── runner.py           # Main scenario runner
├── telemetry.py        # Event recording system
├── report.py           # HTML report generator
├── scenarios/          # YAML scenario files
│   ├── logo_zyvrix_delegated.yaml
│   └── simple_approval.yaml
├── reports/            # Generated reports
│   ├── <scenario>/<run_id>/
│   │   ├── summary.json
│   │   ├── trace.jsonl
│   │   └── report.html
│   └── live_index.jsonl
├── logs/               # Raw telemetry logs
└── artifacts/          # Saved images/prompts
```

## Scenario Format

```yaml
id: logo_zyvrix_delegated
project: _default
max_turns: 8    # Safety limit
max_tool_calls: 5
max_images: 2

steps:
  - user: "I want to design a logo for Zyvrix"
  - expect:
      intent: BRAND_DESIGN_PACKAGE
  
  - user: "you can decide, start generating"
  - expect:
      intent_latched: true
      max_clarifications: 1
      tool_called: generate_media_asset

artifacts:
  save_images: true
  save_prompts: true
```

## Expectations

| Key | Description |
|-----|-------------|
| `intent` | Expected detected intent |
| `intent_latched` | Intent is confirmed for execution |
| `max_clarifications` | Max clarifications <= N |
| `tool_called` | Specific tool was invoked |
| `confidence_gte` | Confidence >= threshold |

## Global Invariants

All scenarios automatically check:
- ≤ 1 clarification per intent
- Approval detected → no more questions
- Memory writes only on EXECUTE
- Only approved assets reused
