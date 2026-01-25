# 📖 User Manual: Social Media Agent (SMA)

This guide explains how to use the CLI agent to plan, research, and create social media content.

---

## 1. Getting Started

### Launching the Agent
Open your terminal and run:
```bash
python agent.py
```
You will see a welcome banner. The agent is now ready for input.

### The "Project" Concept
The agent organizes data into **Projects**. Each project has its own:
*   🧠 **Memory**: Knowledge about your brand/preferences.
*   📂 **Files**: Ingested documents.
*   📊 **Vector Store**: Searchable knowledge base.

**To switch or create a project:**
```text
/project my_new_brand
```
*If the project doesn't exist, it is created automatically.*

---

## 2. Interactive Mode (The "Traffic Light" Flow)

You don't need to know technical details to use the agent. Just talk to it.

### Phase 1: Research (Red Light)
**You say**: "I want to post about AI trends."
**Agent**: "Creating a research plan..."
*   The agent will search the web for "AI trends 2024".
*   It might ask: "Which platform is this for? LinkedIn or Twitter?"

### Phase 2: Design (Yellow Light)
**You say**: "LinkedIn. Make it professional."
**Agent**: "I have found 3 key trends. Here is a plan: [Plan Details]. Shall I proceed?"
*   **Action**: Review the plan.
*   **You say**: "Yes, looks good." (Or "No, change the second point to...")

### Phase 3: Execution (Green Light)
**You say**: "Confirm."
**Agent**: "Generating content..."
*   The agent generates the caption, maybe describes an image, and saves it.
*   It might run tools like `generate_image` if enabled.

---

## 3. Slash Commands (`/`)

These commands control the agent's environment.

| Command | Arguments | Description |
|---------|-----------|-------------|
| `/new` | None | **Reset Context**. Clears the immediate chat history but keeps long-term memory. Use this when starting a completely new task. |
| `/project` | `<name>` | **Switch Project**. Loads a different memory/file set. |
| `/ingest` | `<text>` | **Teach the Agent**. Feeds a text snippet into the Vector Database. Example: `/ingest Our brand color is #FF5733.` |
| `/ingest_file` | `<path>` | **Read File**. Reads a local PDF or TXT file and indexes it. |
| `/memory` | None | **Show Memory**. Lists the "Organic Memories" (facts) the agent has learned about you. |
| `/attach` | `<path>` | **Add Image**. Attaches an image file to your *next* message for analysis. |
| `/usage` | None | **Check Quota**. Shows your current API usage and remaining limits. |
| `/context` | None | **Debug**. Shows the current token count and workflow state. |
| `/help` | None | **Help**. Lists these commands. |

---

## 4. Workflows & Examples

### Example A: The "Brand Expert"
1.  **Ingest your guidelines**:
    ```text
    /ingest_file ./my_brand_voice.pdf
    ```
2.  **Task**: "Write a tweet about our new launch."
3.  **Result**: The agent uses RAG to pull your specific voice rules from the PDF and applies them to the tweet.

### Example B: Visual Planning
1.  **Task**: "Find me visual inspiration for a minimalist coffee brand."
2.  **Agent**: Searches web for "minimalist coffee packaging", extracts patterns.
3.  **Agent**: "I found these patterns: Matte black, sans-serif fonts. Shall I generate a prompt?"
4.  **You**: "Yes."
5.  **Agent**: Generates a detailed Midjourney/DALL-E prompt based on the research.

---

## 5. Troubleshooting

*   **"The agent is stuck in a loop!"**
    *   Type `/new` to hard reset the conversation state.
    *   Or type "STOP" or "CANCEL" to force the controller to reset.

*   **"It's not using my documents."**
    *   Did you switch projects? Check `/project`.
    *   Did you ingest them? Try searching manually or check `/context` logs.

*   **"I hit a usage limit."**
    *   Check `/usage`. You may need to ask an admin to bump your tier in `app/usage.py`.

*   **"I want to wipe everything and start over." (Nuclear Option)**
    *   If you need to completely reset the application's memory, logs, and data, run `.\scripts\hard_reset.ps1` from your terminal. **Warning: This cannot be undone.**
