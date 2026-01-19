# CLI Agent

A production-shaped Python CLI agent with:
- ✅ Conversations (threaded)
- ✅ Projects (isolated memory per project)
- ✅ Tools (calculator + "search project docs")
- ✅ RAG (ingest docs → retrieve relevant chunks)
- ✅ LangGraph orchestration
- ✅ Basic context + memory management (recent messages + rolling summary + scoped retrieval)
- ✅ Comprehensive logging for debugging

## Setup

1. Install dependencies:
```bash
pip install -e .
```

2. Copy `.env.example` to `.env` and add your OpenAI API key:
```bash
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

3. Run the agent:
```bash
python agent.py
```

## Usage

- `/project <name>` - Switch to or create a project
- `/new` - Start a new conversation thread
- `/ingest <text>` - Add text to the project's knowledge base
- `/exit` - Exit the agent

## Logging

The agent includes comprehensive logging for debugging:

- **Log File**: `logs/cli_agent.log` - Contains all DEBUG+ logs with timestamps and file locations
- **Console**: Shows INFO+ level messages for user feedback
- **Singleton Pattern**: Single logger instance ensures consistent logging across all modules

Log levels:
- **DEBUG**: Detailed execution flow, function calls, data structures
- **INFO**: Important events (project switches, queries processed, summaries generated)
- **WARNING**: Non-critical issues (missing config, rejected inputs)
- **ERROR**: Exceptions and failures with full stack traces

All modules log:
- Function entry/exit points
- Important state changes
- Errors with full context
- Performance-relevant operations (DB queries, RAG searches, LLM calls)

## Architecture

- **Projects**: Each project has isolated memory (SQLite) and RAG index (FAISS)
- **Conversations**: Threaded conversations within projects
- **Memory**: Rolling summaries + recent messages for context
- **RAG**: Project-scoped vector search for document retrieval
- **Tools**: Calculator and project doc search
- **Logging**: Singleton file logger with console output

