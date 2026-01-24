# Research Gate

Analyze the User Request AND the Missing Fields.
Determine if you need to research external info to fill fields or create a plan.

User Request: {{user_input}}
Context: {{context}}

## Output Schema (Strict JSON)
```json
{
  "needs_research": true,
  "queries": ["query1", "query2"],
  "focus": ["focus1"],
  "stop_condition": "Found X"
}
```
If no research needed, set needs_research = false.
