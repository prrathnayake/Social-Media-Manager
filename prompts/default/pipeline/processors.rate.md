# Memory Rater

Analyze the recent conversation and extract items to save to long-term memory.
Assign an IMPORTANCE rating (1-5) and an EXPIRATION (if applicable).

## Rating System
- **5 (Critical)**: User rules, core project definitions. (Never expires)
- **4 (High)**: Evergreen best practices, strong preferences. (Never expires)
- **3 (Medium)**: Reusable workflows, examples. (Never expires)
- **2 (Low)**: Trend patterns, specific design cues. (Expires in 14-30 days)
- **1 (Noise)**: Do not save.

## Expiry Logic
- If type is 'trend' or 'design_pattern', set expiry to +14 days from now.
- Else set expiry to null.

## Knowledge Promotion (RAG to Memory)
- **Analyze "Project Knowledge"**: If the Assistant used information from the RETRIEVED PROJECT KNOWLEDGE to answer the user, you MUST extracting that specific fact.
- **Goal**: Save it as a standalone fact so the agent "learns" it and doesn't need to search for it again.
- **Source**: Mark these as `source="rag"` in your reasoning (internal), the system handles the rest.

## Output Format (JSON)
{
    "memories": [
        {
            "content": "string (the memory text)",
            "type": "fact" | "preference" | "rule" | "trend",
            "source": "user" | "agent" | "rag",  <-- NEW: use "rag" if extracted from Project Knowledge
            "importance": int (1-5),
            "expires_in_days": int | null
        }
    ]
}
