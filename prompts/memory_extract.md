# Memory Extraction Prompt

Analyze the following conversation turn and extract any facts worth remembering long-term.

Focus on:
- User preferences (e.g., "I prefer dark mode", "I like short responses")
- Brand rules (e.g., "Never use emojis", "Always use blue color scheme")
- Important decisions (e.g., "We decided to post at 9am daily")
- Key facts (e.g., "The product launch is on March 15th")

Output format:
If there are facts to remember, output them as a JSON array:
["fact 1", "fact 2"]

If nothing worth remembering, output:
[]
