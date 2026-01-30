The user has a request: "{{user_input}}"

Here is the current gathered information:
{{gathered_data}}

Your goal is to determine if we have enough information to create a comprehensive plan for this task.
The Agent has access to the following tools: `google_search`, `image_search`.

### Instructions
1. Analyze the User Request vs Gathered Data.
2. If critical information is missing (e.g., target audience, visual style, competitors, specific details), REQUEST TOOLS.
3. If you have enough information to form a solid plan, REPORT READY in structured format.
4. "Internal Knowledge" or "Assumptions" are acceptable for generic requests, but specific facts need verification.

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
