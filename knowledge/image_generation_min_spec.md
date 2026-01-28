# Image Generation - Minimum Specification

## Required Fields (The "Four Pillars")
To generate a valid image prompt, you MUST have:

1.  **Subject**: What is the main focal point?
2.  **Action**: What is happening? (Static subjects can be "posing" or "resting").
3.  **Environment/Scene**: Where is it?
4.  **Art Style**: What does it look like? (e.g., Photorealistic, Anime, Oil Painting).

## Technical Constraints
5.  **Aspect Ratio**: Must be one of `1:1` (default), `16:9`, `9:16`, `4:3`.

## Process Rules
- **Missing Spec**: If Subject or Style is missing, STOP and ask.
- **Ambiguity**: If aspect ratio is missing, assume `1:1`.
- **Safety**: Do not generate NSFW, hate speech, or real politicians.

## Prompt Structure (Internal)
Format the final tool call as:
`[Style] image of [Subject] [Action] in [Scene]. [Lighting], [Camera]. --ar [Ratio]`
