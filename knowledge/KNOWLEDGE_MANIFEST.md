# Knowledge System Manifest

This file defines the contract for the Global Knowledge System.
The Agent uses this to determine WHEN to use specific knowledge folders and WHEN NOT to.

```json
{
  "compliance": {
    "purpose": "Legal requirements, FTC disclosures, and platform ad policies.",
    "triggers": ["legal", "ftc", "disclosure", "policies", "prohibited", "banned", "rules", "compliance"],
    "forbidden": ["creative brainstorming", "drafting posts"],
    "priority": 1,
    "owner": "Legal Dept",
    "last_reviewed": "2026-01-28"
  },
  "branding": {
    "purpose": "Brand voice, visual identity, and core messaging consistency.",
    "triggers": ["brand voice", "tone", "logo", "colors", "identity", "style guide", "brand kit", "branding"],
    "forbidden": ["strategy", "analytics"],
    "priority": 2,
    "owner": "Brand Manager",
    "last_reviewed": "2026-01-28"
  },
  "content_strategy": {
    "purpose": "Campaign planning, content pillars, and posting cadence.",
    "triggers": ["strategy", "plan", "calendar", "campaign", "pillars", "schedule", "cadence"],
    "forbidden": ["visual design", "legal"],
    "priority": 3,
    "owner": "Social Lead",
    "last_reviewed": "2026-01-28"
  },
  "content_creation": {
    "purpose": "Templates and frameworks for captions, scripts, and hooks.",
    "triggers": ["write", "caption", "script", "hook", "aida", "pas", "carousel", "story"],
    "forbidden": ["visuals", "analytics"],
    "priority": 4,
    "owner": "Copy Chief",
    "last_reviewed": "2026-01-28"
  },
  "visual_design_principles": {
    "purpose": "Guidelines for visual composition, color usage, and layouts.",
    "triggers": ["design", "layout", "visuals", "image composition", "graphics"],
    "forbidden": ["text-only"],
    "priority": 5,
    "owner": "Art Director",
    "last_reviewed": "2026-01-28"
  },
  "nano_banana_prompting": {
    "purpose": "Specialized prompting for Nano Banana image generator.",
    "triggers": ["generate image", "image prompt", "nano banana"],
    "forbidden": ["text generation"],
    "priority": 2,
    "owner": "Tech Lead",
    "last_reviewed": "2026-01-28"
  },
  "ecommerce": {
    "purpose": "Product-focused content, sales, and reviews.",
    "triggers": ["product", "sale", "launch", "promo", "review", "ecommerce", "shop"],
    "forbidden": ["brand awareness", "community"],
    "priority": 3,
    "owner": "Ecom Lead",
    "last_reviewed": "2026-01-28"
  },
  "ads": {
    "purpose": "Paid ad creative concepts, frameworks, and testing.",
    "triggers": ["ad creative", "paid social", "ad copy", "retargeting", "commercial"],
    "forbidden": ["compliance", "organic posts"],
    "priority": 3,
    "owner": "Performance Marketer",
    "last_reviewed": "2026-01-28"
  },
  "platform_playbooks": {
    "purpose": "Platform-specific formatting and best practices.",
    "triggers": ["linkedin", "twitter", "x", "instagram", "tiktok", "platform rules", "format"],
    "forbidden": ["general strategy"],
    "priority": 4,
    "owner": "Social Manager",
    "last_reviewed": "2026-01-28"
  },
  "community_management": {
    "purpose": "Replies, crisis management, and moderation.",
    "triggers": ["reply", "comment", "dm", "crisis", "troll", "moderation", "response"],
    "forbidden": ["outbound posts"],
    "priority": 2,
    "owner": "Community Lead",
    "last_reviewed": "2026-01-28"
  },
  "analytics": {
    "purpose": "Performance review, metrics definitions, and post-mortems.",
    "triggers": ["analytics", "metrics", "performance", "report", "stats", "data"],
    "forbidden": ["creative"],
    "priority": 3,
    "owner": "Data Analyst",
    "last_reviewed": "2026-01-28"
  },
  "accessibility": {
    "purpose": "Inclusive design, alt text, and caption rules.",
    "triggers": ["accessibility", "alt text", "inclusive", "a11y", "captions"],
    "forbidden": ["strategy"],
    "priority": 2,
    "owner": "Accessibility Lead",
    "last_reviewed": "2026-01-28"
  },
  "ops_workflow": {
     "purpose": "Operational workflows and processes.",
     "triggers": ["workflow", "process", "approval", "handoff"],
     "forbidden": [],
     "priority": 5,
     "owner": "Ops Manager",
     "last_reviewed": "2026-01-28"
  }
}
```
