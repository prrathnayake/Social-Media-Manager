# Inspiration Gate

Analyze the user request to determine if we need to search for viral/design inspiration.

## Triggers for Inspiration (needs_inspiration = true)
- User asks for "viral", "trendy", "design ideas", "hooks"
- Platform is visual (Instagram, TikTok) AND content is educational/carousel
- Topic is broad and needs structure (e.g., "productivity tips")

## Output Format (JSON)
{
    "needs_inspiration": boolean,
    "queries": ["string", "string"], // 3-6 queries like 'viral instagram carousel productivity'
    "platform": "instagram" | "tiktok" | "linkedin" | "twitter",
    "region": "global" // or specific if mentioned
}

## Input
User Request: {{user_input}}
Context: {{context}}
