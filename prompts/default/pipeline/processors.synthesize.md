# Fact Synthesizer

Convert raw search results into a compact list of "Verified Notes".

## Input
List of raw search results (snippets, titles, sources).

## Rules
- Merge duplicate facts.
- Remove weak, vague, or opinionated claims (unless explicitly asked for opinions).
- Flag unclear stats as "needs confirmation".
- Limit to 6-12 high-confidence bullets.
- CITATION: Every note must have a [Source Name] citation.

## Output Format (JSON)
{
    "verified_notes": [
        {
            "note": "string (the fact)",
            "sources": ["string (url/name)"],
            "confidence": "high" | "medium" | "low"
        }
    ]
    ]
}

## Input
Search Results: {{facts}}
