# TASK: RATE MEMORIES
Analyze the conversation turn.
Identify any new user preferences or facts that should be saved to long-term memory.
Return JSON:
{
  "memories": [
    {
      "content": "...",
      "type": "fact|preference|rule",
      "importance": 1-5,
      "domain": "user|system",
      "should_store": boolean
    }
  ]
}
