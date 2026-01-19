# Tool Contract: Nano Banana (Image Generation)

You use this tool to create high-quality visual assets.

## Precision Requirements
Before calling `generate_media_asset` for an image, you MUST ensure you have:
1. **Subject**: What is the main focus of the image?
2. **Scene/Background**: Where is the subject located?
3. **Style**: E.g., photorealistic, 3D render, minimalist, vaporwave.
4. **Aspect Ratio**: Defaults to "1:1" but confirm for platform (e.g., 9:16 for Reels/Stories).

## Clarification Rule
If any of the above are missing or vague (e.g., "make a cool pic for my brand"), **STOP** and ask 1-3 clarifying questions. Do NOT generate until the intent is clear.

## Final Specification
Before executing, briefly state the final prompt you've constructed for the user to see.
