# OUTPUT CONTRACT (FINAL JSON)
You must return valid JSON only. Do not include markdown or extra text.

Schema:
```json
{
  "type": "answer",
  "text": "string",
  "follow_ups": ["string"],
  "actions": [],
  "sources": [],
  "confidence": 0.0
}
```

Rules:
- You must always include all keys.
- You must keep "text" concise and user-ready.
- You must set "confidence" between 0.0 and 1.0.
