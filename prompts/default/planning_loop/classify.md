Context Report:
{{context_report}}

You must CLASSIFY the user's request into a specific functional domain.
Available Domains:
- **SOCIAL_CONTENT**: Creating posts, captions, hooks, carousels.
- **BRANDING**: Logos, brand kits, style guides, brand voice.
- **VIDEO**: Video scripts, storyboards, simple Remotion-based videos.
- **DESIGN**: Social assets, thumbnails, banners, simple layouts.
- **COPYWRITING**: Copy-focused deliverables (landing copy, ad copy, hooks).
- **STRATEGY**: Content strategy, calendars, audits, growth plans.
- **ANALYTICS**: Reporting, metrics interpretation, KPI planning.
- **OPS_SCHEDULING**: Scheduling operations, cadence/timezone planning.
- **UNKNOWN**: If you truly cannot classify.

You must output JSON:
```json
{
  "domain": "SOCIAL_CONTENT", 
  "job_type": "Instagram Carousel", // Specific job type
  "reasoning": "User asked for..."
}
```
