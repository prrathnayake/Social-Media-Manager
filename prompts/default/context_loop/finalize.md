The user request: "{{user_input}}"

We have gathered the following verified data:
{{gathered_data}}

Internal/Organic Memories:
{{memories}}

### Instructions
You must synthesize all this information into a "Context Report".
This report will be passed to a Planner AI.
You must structure it clearly:
- **User Intent**: What are they strictly asking for?
- **Key Facts**: Verified data found.
- **Visual/Style Direction**: Patterns found.
- **Constraints**: Identified from request or memory.
- **Missing/Assumed**: What is still ambiguous but acceptable to proceed with.

You must not be efficient. You must be detailed.

### Output Schema (JSON)
You must return valid JSON:
```json
{
  "context_report": "string"
}
```
