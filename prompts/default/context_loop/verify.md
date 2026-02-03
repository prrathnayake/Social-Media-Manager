The user has a request: "{{user_input}}"

Here is the current gathered information:
{{gathered_data}}

You must determine if we have enough information to create a comprehensive plan for this task.
The Agent has access to the following tools: `google_search`, `image_search`.

### Instructions
1. You must analyze the User Request vs Gathered Data.
2. You must, if critical information is missing (e.g., target audience, visual style, competitors, specific details), request tools.
3. You must, if you have enough information to form a solid plan, report READY in structured format.
4. You must treat "Internal Knowledge" or "Assumptions" as acceptable for generic requests, but you must verify specific facts.

### Output Schema (JSON)
```json
{
  "status": "INCOMPLETE" | "READY",
  "missing_info": ["list", "of", "items"],
  "tool_calls": [
    {"tool": "google_search", "query": "..."},
    {"tool": "image_search", "query": "..."}
  ],
  "reasoning": "Explain why you need this info or why it is ready."
}
```
