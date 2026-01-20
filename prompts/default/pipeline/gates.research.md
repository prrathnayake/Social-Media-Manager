# Research Gate

Analyze the user request and determine if external research is needed.

## Triggers for Research (needs_research = true)
- User asks for "latest", "current", "news", or "stats"
- Educational content requiring high accuracy (definitions, API changes)
- Comparisons (e.g., "X vs Y") or Pricing/Specs
- Safety, legal, or policy questions
- Explicit requests for sources

## Output Format (JSON)
{
    "needs_research": boolean,
    "queries": ["string", "string"], // 3-6 targeted search queries
    "scope": "overview" | "how-to" | "comparison" | "latest",
    "freshness_required": boolean, // true if stats/news
    "stop_condition": 3 // minimum sources
}

## Input
User Request: {{user_input}}
Context: {{context}}
