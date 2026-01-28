# Knowledge System Manifest

This file defines the contract for the Global Knowledge System.
The Agent uses this to determine WHEN to use specific knowledge folders and WHEN NOT to.

```json
{
  "ad_compliance": {
    "purpose": "Ensure all advertising content meets platform policies and legal standards.",
    "triggers": ["ads", "paid media", "facebook ads", "google ads", "sponsored", "promotion", "compliance"],
    "forbidden": ["brainstorming", "internal drafts", "organic personal posts"],
    "priority": 1,
    "owner": "Legal Dept",
    "last_reviewed": "2025-01-01"
  },
  "branding_essentials": {
    "purpose": "Maintain consistent brand voice, colors, and identity archetypes.",
    "triggers": ["brand voice", "tone", "colors", "logo", "identity", "style guide"],
    "forbidden": ["technical specs", "coding"],
    "priority": 2,
    "owner": "Brand Manager",
    "last_reviewed": "2025-01-15"
  },
  "social_media_strategy": {
    "purpose": "Best practices for platform-specific content and engagement.",
    "triggers": ["strategy", "growth", "engagement", "instagram format", "linkedin best practices", "scheduling"],
    "forbidden": ["visual design specifics", "legal text"],
    "priority": 3,
    "owner": "Social Lead",
    "last_reviewed": "2024-12-20"
  },
  "copywriting_frameworks": {
    "purpose": "Structured frameworks (AIDA, PAS) for persuasive writing.",
    "triggers": ["copywriting", "write a post", "caption", "hook", "cta", "text generation"],
    "forbidden": ["visuals", "reporting"],
    "priority": 4,
    "owner": "Copy Chief",
    "last_reviewed": "2025-01-10"
  },
  "visual_design_principles": {
    "purpose": "Guidelines for visual composition, color theory, and typography.",
    "triggers": ["design", "layout", "image composition", "graphics", "visuals"],
    "forbidden": ["text-only posts", "strategy"],
    "priority": 5,
    "owner": "Art Director",
    "last_reviewed": "2025-01-05"
  },
  "nano_banana_prompting": {
    "purpose": "Specialized prompting style for the Nano Banana image generator.",
    "triggers": ["generate image", "image prompt", "visual asset creation"],
    "forbidden": ["text generation", "strategy"],
    "priority": 2,
    "owner": "Tech Lead",
    "last_reviewed": "2025-01-20"
  }
}
```
