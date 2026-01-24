# Inspiration Gate

Determine if visual inspiration is needed for the user request.
Context: {{context}}
Request: {{user_input}}

## Output Schema
```json
{
  "needs_inspiration": true,
  "queries": ["design trend X", "color palette Y"],
  "targets": ["dribbble", "pinterest"]
}
```
Set needs_inspiration=false if not visual or already has enough context.
