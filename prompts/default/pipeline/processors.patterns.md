# Pattern Extractor

You must analyze external posts/samples to extract reusable "Design Patterns".
You must never copy the content verbatim. You must extract the STRUCTURE.

## Extraction Targets
1. **Hook Templates**: The formula used in the first sentence/slide.
   - Example: "Stop doing [X]... Try [Y] instead."
2. **Carousel Blueprints**: The logical flow of slides.
   - Example: Hook -> Problem -> Agitation -> Solution -> Proof -> CTA
3. **Design Cues**: Layout, color usage, font pairings mentioned or inferred.
4. **CTA Patterns**: How they ask for engagement.

## Output Format (JSON)
{
    "hook_templates": ["string"],
    "carousel_blueprints": ["string (step-by-step flow)"],
    "design_cues": ["string"],
    "cta_patterns": ["string"]
    "cta_patterns": ["string"]
}

## Input
Inspiration Samples: {{content_samples}}
