Context Report:
{{context_report}}

You must CLASSIFY the user's request into a specific functional domain.
Available Domains:
- **CONTENT_CREATION**: Creating posts, captions, stories.
- **MEDIA_GENERATION**: Creating images, videos, audio.
- **BRANDING**: Creating brand kits, logos, style guides.
- **STRATEGY**: Planning calendars, audits, analysis.
- **UTILITY**: Resizing, converting, simple tools.

You must output JSON:
```json
{
  "domain": "CONTENT_CREATION", 
  "job_type": "Instagram Carousel", // Specific job type
  "reasoning": "User asked for..."
}
```
