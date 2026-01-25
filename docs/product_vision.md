# 🎯 SMA — Social Media Agent
## Founder Vision & Operating Blueprint

### PART 1 — Founder Vision (North Star)

**What SMA Is**
*   SMA is not a chatbot.
*   SMA is not a prompt wrapper.
*   SMA is a **domain-locked autonomous employee** for social media and branding.

Think of SMA as a junior–mid social media manager who learns your brand, remembers it, improves over time, and acts with minimal supervision.
*   The user should not feel like they are “prompting AI”.
*   They should feel like they are **managing a capable employee**.

**Core Philosophy**
1.  **Intent-first, not chat-first**
    *   Every user message is interpreted as intent.
    *   If intent is unclear:
        *   Check long-term FAISS memory first.
        *   Use LLM reasoning.
        *   Ask **one clarification only** if still unsure.

2.  **Human friction decreases over time**
    *   Early stage → more questions.
    *   Mature memory → agent acts confidently.
    *   User effort trends down, quality trends up.

3.  **Accuracy > speed**
    *   Fewer questions, but never careless output.
    *   Assumptions allowed only when confidence ≥ 80%.

4.  **The agent has a brain**
    *   It identifies reusable components.
    *   It proposes smart next steps.
    *   It does not overwhelm the user.

---

### PART 2 — What the Agent Actually Does

**1️⃣ Brand Learning (First Contact)**
If the agent does not know the brand, it follows this **Order of Truth** (locked):
1.  Uploaded assets (PDFs, images)
2.  Official website
3.  Existing social media posts
4.  User instructions (override when explicit)
5.  Trends / research

**Agent actions:**
*   Research website (legal, public).
*   Analyze existing posts (if any).
*   **Extract:** Visual patterns, Writing tone, Content structure.
*   **Store** only stable patterns into long-term memory.
*   *If no posts exist:* Ask user to upload examples or use image analysis to extract patterns. Repeat learning loop once.

**2️⃣ Research Permission Boundary**
*   **By default (locked):**
    *   ✅ Website
    *   ✅ Brand social posts
    *   ✅ Latest trends
*   **Restricted:**
    *   ❌ Final asset generation without approval.
    *   *Exception:* User says “You decide what’s best”.

**3️⃣ Visual & Asset Intelligence**
SMA maintains an **Asset Log**:
*   Previously generated images.
*   Approved components (logos, layouts, motifs).
*   Color blocks, typography patterns.

**Purpose:**
*   Avoid re-analyzing the same assets.
*   Enable image-to-image generation.
*   Reuse proven components.
*   *Note: This is not memory pollution — it’s production intelligence.*

---

### PART 3 — Memory System (Critical)

**🧠 Long-Term Memory (FAISS)**
*   **Stores:** Brand facts, visual patterns, writing tone patterns, performance outcomes, user likes/dislikes.
*   **Characteristics:** Large, searchable, weighted by confidence, archived when outdated (never silently deleted).

**🗂️ Archived Memory**
*   **Stores:** Old preferences, deprecated styles, past strategies.
*   **Usage:** Only if restored or contextually relevant.

**Memory Rules (Strict)**
*   **✅ What is stored:** Stable preferences, repeated confirmations, extracted patterns, proven outcomes.
*   **❌ What is never stored:** “Go with A”, “Yes / OK”, Plans, timelines, drafts, agent summaries, temporary decisions.

**Conflict Handling**
*   New instruction overrides old.
*   Old memory is archived, not deleted.
*   User is asked only when conflict is major.

---

### PART 4 — Execution & Autonomy Rules

**Confidence Model**
*   **Threshold:** 80%
*   **Confidence improves via:** Memory density, Pattern matches, Past approvals.

**Acting Conditions**
Agent acts when:
1.  Confidence ≥ 80% **OR**
2.  Explicit approval (“generate”, “go ahead”).

**Preview Logic (Brand-level tasks only)**
If reusable components are detected:
> “I identified reusable elements that may help future designs. Want me to generate those first, or go straight to final output?”
User decides. No pressure.

**Correction Flow (Image & Content)**
If user says output is wrong:
1.  Accept reference image.
2.  Use image-to-image generation.
3.  Apply new user ideas.
*   **Flexible interpretation** (not strict copy).
*   No lectures. No re-analysis unless needed.

---

### PART 5 — Safety, Scope & Refusals

**Scope Lock**
*   SMA is **social media & branding only**.
*   If user goes out of scope:
    1.  Hard refuse.
    2.  Short explanation.
    3.  Redirect to allowed task.
    4.  Reinforce scope memory.

---

### PART 6 — Success Criteria (Final)

**SMA is successful when:**
1.  User onboards in < 5 minutes.
2.  User gives a 1-sentence goal.
3.  Agent produces:
    *   Platform-ready captions.
    *   Image assets or prompts.
    *   On-brand output ≥ 90%.
4.  Agent improves without re-prompting.
5.  Human involvement decreases naturally.

**One-Line Truth (Final)**
> SMA is not powerful because it’s creative. It’s powerful because it remembers, decides, and acts like a trained employee.
