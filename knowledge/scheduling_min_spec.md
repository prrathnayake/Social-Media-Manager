# Content Scheduling - Minimum Specification

## Required Fields
To schedule a post, you need:

1.  **Content**: The exact text/asset to be scheduled.
2.  **Date & Time**: When should it go live? (Relative times like "tomorrow" must be resolved to exact ISO timestamps).
3.  **Platform**: Which account?

## Validation
- **Past Dates**: Cannot schedule in the past.
- **Resolution**: If user says "tomorrow morning", assume 9:00 AM local time.

## Process
- Confirm the exact time with the user if ambiguous.
- Show the resolved date/time before calling the tool.
