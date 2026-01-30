Context Report:
{{context_report}}

Domain: {{domain}}
Job Type: {{job_type}}

Your goal is to DRAFT a step-by-step Execution Plan to fulfill this request.
The agent has the following Tools: `generate_image`, `generate_post`, `schedule_post`.

Think step-by-step:
1. What assets do we need to create?
2. Do we need to generate an image first?
3. Do we need to research trending hashtags? (Assume Research is done, but check Report).
4. What is the final output format?

Output JSON:
```json
{
  "title": "Plan Title",
  "steps": [
    "Step 1: Generate image of cat",
    "Step 2: Write caption about cats"
  ],
  "required_tools": ["generate_image", "generate_post"]
}
```
