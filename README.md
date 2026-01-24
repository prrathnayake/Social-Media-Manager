# Social Media Agent (SMA)

A production-grade Python CLI agent for social media content creation with:
- ✅ Multi-project support with isolated memory
- ✅ LangGraph-based orchestration
- ✅ RAG (document ingestion + semantic search)
- ✅ Tool integration (calculator, web search, image generation)
- ✅ Usage limits & quotas
- ✅ Security hardening (path traversal, SSRF, prompt injection protection)

## Quick Start

```bash
# 1. Install dependencies
pip install -e .

# 2. Configure environment
cp .env.example .env
# Edit .env with your API keys:
#   OPENAI_API_KEY (required)
#   TAVILY_API_KEY (optional - web search)
#   KIE_API_KEY (optional - image generation)

# 3. Run the agent
python agent.py
```

## Commands

| Command | Description |
|---------|-------------|
| `/project <name>` | Switch/create project |
| `/new` | Start new conversation |
| `/chats` | List conversations |
| `/ingest <text>` | Add text to knowledge base |
| `/ingest_file <path>` | Ingest PDF/TXT file |
| `/attach <path>` | Attach image to next message |
| `/memory` | List active memories |
| `/usage` | View usage limits |
| `/login <user> <pass>` | Login |
| `/register <user> <pass>` | Register |
| `/help` | Show all commands |

## Project Structure

```
SMA/
├── app/                 # Core application code
│   ├── graph.py         # LangGraph workflow
│   ├── processors.py    # LLM processors
│   └── tools/           # Tool implementations
├── prompts/             # Centralized prompt templates
├── memory/              # Memory management
├── knowledge/           # RAG source files (gitignored)
├── data/                # User data (gitignored)
├── tests/               # Test suite
└── agent.py             # CLI entry point
```

## Testing

```bash
pytest tests/           # Run all tests
pytest -v               # Verbose output
```

## Security

- **Scope Guard**: Blocks non-social-media queries
- **Path Traversal Protection**: Jails file operations
- **RAG Injection Protection**: Untrusted content tagging
- **Audit Logging**: Security events in `logs/audit.jsonl`

## License

MIT
