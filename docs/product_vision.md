# 🎯 Product Vision & Scope

**Project**: Social Media Agent (SMA)
**Goal**: To build the "Agent Zero" of Social Media Management.

## 1. The Vision ("The North Star")

We are not building a simple chatbot or a script that posts to Twitter.
We are building an **Autonomous Employee**.

Imagine hiring a junior social media manager.
*   You don't tell them "Write 50 characters about X".
*   You tell them: "Here is my brand guide. We need to grow on LinkedIn. Go."

**The SMA aims to be that employee.** It proactively:
1.  **Learns your Brand**: Reads your PDFs, website, and past posts (`/ingest`).
2.  **Researches Trends**: scours the web for what is viral *right now* (`research_gate`).
3.  **Visualizes Content**: Finds inspiration and designs text-to-image prompts (`inspiration_gate`).
4.  **Executes**: Generates the final assets and schedules them (`generate` + `run_tools`).
5.  **Improves**: Remembers what you liked and disliked for next time (`Organic Memory`).

## 2. Project Scope

### ✅ In Scope (The Core)
*   **Content Strategy**: Planning calendars, brainstorming angles.
*   **Asset Creation**: Writing high-quality hooks, captions, and generating image prompts.
*   **Brand Adherence**: Strict RAG integration to follow tone-of-voice and design rules.
*   **Multi-Platform**: Tailoring content for LinkedIn (professional), X (punchy), and Instagram (visual).
*   **Autonomy**: The ability to take a high-level goal ("Promote the webinar") and break it down into tasks.

### ❌ Out of Scope (For Now)
*   **Direct Social Media API Integration**: We currently stop at *generating* the content. We do not use the Twitter/LinkedIn APIs to *publish* mainly to avoid expensive developer accounts/approvals during dev. (Future feature).
*   **Video Generation**: We generate *scripts* for Reels/TikToks, but not the actual video files (beyond static placeholders).
*   **General Assistant Tasks**: This agent will refuse to write Python code, solve math homework, or explain quantum physics (enforced by `ScopeGuardian`).

## 3. The "Why"
Most AI tools are "Stateless". You have to re-prompt them every time: *"Remember, I like short sentences..."*.
SMA is **Stateful**. It has a database. It has memory. It gets better the more you use it.

## 4. Success Criteria
The project is considered successful when:
1.  A user can onboard in < 5 minutes (`/ingest`).
2.  The user can give a 1-sentence brief ("Launch Week").
3.  The agent returns a fully ready-to-post campaign (Images + Text) that is 90% on-brand.
