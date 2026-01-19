# Social Media Agent (SMA) Project Report

## 1. Executive Summary
The **Social Media Agent (SMA)** is a Python-based **Command Line Interface (CLI)** tool designed to function as an intelligent assistant for social media management. Built upon a modular architecture, it orchestrates multiple specialized AI agents to help users generate content, create media assets, and schedule posts for platforms like Twitter and Instagram.

The system features **threaded conversations**, **isolated project memory**, and **Retrieval-Augmented Generation (RAG)** to allow it to learn from user-uploaded documents (e.g., brand guidelines).

## 2. Technical Architecture

### Core Technology Stack
- **Language**: Python 3.x
- **Orchestration**: [LangGraph](https://langchain-ai.github.io/langgraph/) & [LangChain](https://www.langchain.com/) for managing complex agent workflows and state.
- **AI Models**: OpenAI (GPT-4/3.5) for text generation and reasoning.
- **Database**: SQLite for structured data (memory, logs) and FAISS for vector search (RAG).
- **Interface**: [Rich](https://github.com/Textualize/rich) library for a polished terminal UI.
- **Configuration**: Pydantic for settings validation and `.env` for secrets management.

### System Design
The project follows a **Micro-Agent** pattern where specialized modules handle specific tasks, orchestrated by a central graph:

1.  **Project Isolation**: Data is siloed by "Project". Each project has its own:
    -   `project.sqlite3`: Stores interaction history (memory).
    -   `rag_faiss/`: Stores vector embeddings for RAG.
    -   Preferences and templates.

2.  **Agent Workflow**: User queries are processed through a LangGraph workflow that integrates:
    -   **Context Retrieval**: Fetches relevant info from RAG and recent conversation history.
    -   **Tool Execution**: Calls capability-specific tools (Image Gen, Posting).
    -   **Response Generation**:Synthesizes the final answer.

## 3. Key Features & Components

### A. Content Generation (`agents/content_generator.py`)
-   **Templated Creation**: Uses platform-specific templates (e.g., Twitter vs Instagram).
-   **Style Adaptation**: Adapts tone and hashtags based on user preferences and context.
-   **Logic**: Merges defaults, stored preferences, and active context to derive the final prompt for the LLM.

### B. Media Processing (`agents/media_processor.py`)
-   **Image Generation**: Integrates with a tool called "Nano Banana Pro" (likely a wrapper or mock for an image model like DALL-E or Stable Diffusion).
-   **Automation**: Can auto-generate images based on the text content of a post.

### C. Tools & Automation (`tools/`)
-   **Social Platforms**: Currently includes mock implementations (`tools/social_platforms.py`) for:
    -   **Twitter**: Simulates posting updates.
    -   **Instagram**: Simulates image/caption uploads.
-   **RAG System**: Allows users to `/ingest` text documents. The agent uses this "knowledge base" to answer questions or align content with specific guidelines.

### D. User Interface (`app/cli.py`)
A comprehensive CLI that supports:
-   **Sessions**: Maintain context across multiple turns of conversation.
-   **Commands**:
    -   `/project <name>`: Switch/Create workspace.
    -   `/new`: Reset conversation thread.
    -   `/ingest <text>`: Add knowledge.
    -   `/exit`: Quit.

## 4. Project Structure

```text
SMA/
├── agent.py                 # Entry point
├── agents/                  # Specialized Agent Logic
│   ├── content_generator.py # Text content creation
│   ├── media_processor.py   # Image generation handling
│   ├── scheduler.py         # Post scheduling logic
│   └── analytics.py         # Performance tracking
├── app/                     # Core Application Framework
│   ├── cli.py               # Human Interaction Layer
│   ├── graph.py             # LangGraph workflow definition
│   ├── rag.py               # RAG/Vector store logic
│   └── db.py                # Database connections
├── memory/                  # State Management
│   ├── core.py              # Chat history storage
│   └── preferences.py       # User/Project settings
├── tools/                   # External Integrations
│   ├── social_platforms.py  # Twitter/IG API mocks
│   └── nano_banana.py       # Image gen tool wrapper
└── data/                    # Local storage (DBs, Indices)
```

## 5. Current Implementation Status
-   **Core Framework**: Fully functional (CLI, Memory, RAG, Graph).
-   **Logic**: Content generation and Media processing logic is implemented.
-   **Integrations**: Social platform interactions are currently **Simulated** (Mock APIs) and would need to be replaced with real API calls for production use.
-   **Verification**: Includes a test script (`scripts/verify_agent.py`) to validate end-to-end workflows (Content -> Image -> Schedule).
