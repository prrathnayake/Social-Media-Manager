# CLI Agent

A production-shaped Python CLI agent with:
- ✅ Conversations (threaded)
- ✅ Projects (isolated memory per project)
- ✅ Tools (calculator + web search + image generation)
- ✅ RAG (ingest docs → retrieve relevant chunks)
- ✅ LangGraph orchestration
- ✅ Scope Guard (social media tasks only)
- ✅ Usage Limits & Quotas
- ✅ Security Hardening (path traversal, SSRF, prompt injection protection)
- ✅ Comprehensive logging for debugging

## Setup

1. Install dependencies:
```bash
pip install -e .
```

2. Copy `.env.example` to `.env` and add your API keys:
```bash
cp .env.example .env
# Edit .env and add: OPENAI_API_KEY, TAVILY_API_KEY (optional), KIE_API_KEY (optional)
```

3. Run the agent:
```bash
python agent.py
```

## Usage

- `/project <name>` - Switch to or create a project
- `/new` - Start a new conversation thread
- `/ingest <text>` - Add text to the project's knowledge base
- `/ingest_file <path>` - Ingest a file (PDF, TXT, MD)
- `/attach <path>` - Attach an image to the next message
- `/usage` - View current usage limits
- `/memory` - List active memories
- `/exit` - Exit the agent

## Testing

Run the full test suite:
```bash
pytest tests
```

Run specific test files:
```bash
pytest tests/test_security_critical.py
pytest tests/test_integration_graph.py
```

All test outputs are stored in `tests/` directory.

## Security

The agent includes multiple security layers:
- **Scope Guard**: Blocks non-social-media queries at the graph entry point
- **Path Traversal Protection**: `safe_join()` jails file operations to data directories
- **File Extension Whitelist**: Only safe extensions allowed (pdf, txt, md, png, jpg, etc.)
- **RAG Injection Protection**: Retrieved content wrapped in UNTRUSTED tags
- **Audit Logging**: Security events logged to `logs/audit.jsonl`

## Logging

- **Log File**: `logs/cli_agent.log` - Contains all DEBUG+ logs
- **Audit Log**: `logs/audit.jsonl` - Security events (file uploads, scope violations)
- **Console**: Shows INFO+ level messages

## Architecture

- **Projects**: Each project has isolated memory (SQLite) and RAG index (FAISS)
- **Conversations**: Threaded conversations within projects
- **Memory**: Rolling summaries + recent messages for context
- **RAG**: Project-scoped vector search for document retrieval
- **Tools**: Calculator, web search, image generation (Nano Banana Pro)
- **Guards**: Scope classification, usage limits, file validation
