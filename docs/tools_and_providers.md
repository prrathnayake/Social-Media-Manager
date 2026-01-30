# Tools & Providers

## 1. Search Providers
The agent supports a pluggable search architecture, allowing you to switch backends based on availability or cost.

**Configuration**: Set `.env` variable `SEARCH_PROVIDER`.

### Supported Providers (`app/tools/search_providers.py`)

*   **Tavily** (`tavily`):
    *   **Best For**: LLM Agents. Returns clean, parsed content optimized for RAG.
    *   **Requires**: `TAVILY_API_KEY`.
    
*   **SerpAPI** (`serpapi`):
    *   **Best For**: Raw Google Search results, Maps, News.
    *   **Requires**: `SERPAPI_API_KEY`.

*   **OpenAI Deep Research** (Expected):
    *   *Planned*: Uses `o1` or recursive calls to perform deep web analysis.

## 2. Core Toolset (`app/agent_tools.py`)

These tools are bound to the LLM during the `EXECUTE` phase.

| Tool Name | Description |
|-----------|-------------|
| `generate_social_content` | Creates text captions, tweets, or posts. |
| `generate_media_asset` | Mock tool (or DALL-E integration) to generate images. |
| `generate_video` | **NEW** Creates videos using Remotion (React + Node.js). Supports promo videos, animated text, branded clips. Props: `titleText`, `subtitleText`, `primaryColor`. |
| `schedule_post` | Adds an entry to the scheduling calendar. |
| `update_image_brief` | Refines the technical specs for image generation. |
| `search_web` | Performs live internet search using the configured provider. |
| `analyze_image` | Uses GPT-4o Vision to describe an image file. |
| `calculator` | Simple math for budget/metric calculations. |

## 3. Adding a New Tool

1.  **Define**: Create the function in `app/tools/my_tool.py`.
2.  **Decorate**: Use `@tool` from `langchain_core.tools`.
3.  **Register**: Add to the `tools` list in `app/graph.py`.
4.  **Policy**: Ensure `UsageGuard` or `PolicyGuard` is added if the tool is expensive or sensitive.
