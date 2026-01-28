# Social Media Post - Minimum Specification

## Required Fields
To generate a social media post, the following fields are strictly required:

1.  **Platform**: Where will this be posted? (e.g., LinkedIn, Twitter/X, Instagram).
2.  **Topic/Subject**: What is the post about?
3.  **Target Audience**: Who is this for? (Implicitly "General Professional" if unspecified).
4.  **Goal**: What is the purpose? (e.g., Engagement, Sales, Thought Leadership).

## Style Guidelines
- **Internal Monologue**: Verify you have these fields before generating.
- **Missing Data**: If Platform or Topic is missing, STOP and ask the user.
- **Tone**: Match the platform defaults if not specified (LinkedIn = Professional, Twitter = Casual).

## Output Rules
- Do NOT use hashtags unless requested or standard for the platform.
- Do NOT add "Here is your post" preamble. Return ONLY the content.
