The Plan has been APPROVED.

Final Plan:
{{current_plan}}

Context Report:
{{context_report}}

You must output the FINAL INSTRUCTIONS for the Execution Engine.
This will be used to construct the final prompt for the Generation Node.

You must use this format inside the JSON string:
Markdown with clear headers.
You must include:
- **Objective**: ...
- **Style Guide**: (Extracted from report)
- **Key Constraints**: ...
- **Execution Steps**: ...

### Output Schema (JSON)
You must return valid JSON:
```json
{
  "final_prompt": "string"
}
```
