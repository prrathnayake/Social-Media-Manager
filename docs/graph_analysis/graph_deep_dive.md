# Agent Graph Deep Dive Analysis

## Overview
This document provides a comprehensive technical breakdown of the `Social-Media-Manager` agent graph. It details the state machine flows, decision logic, and the mapping between graph nodes and their underlying LLM prompts.

## Graph Architecture (Nodes)

The graph defines a **Plan-and-Execute** architecture with a central `ControlDecision` router that manages traffic between research, inspiration, and execution phases.

### 1. Scope & Guard Layer
| Node Name | Logic / Class | Prompt ID | Purpose |
| :--- | :--- | :--- | :--- |
| **`scope_node`** | `ScopeGuardian` | `guard.scope` | First line of defense. Classifies input as `SOCIAL_MEDIA_RELATED` (Allow) or `OUT_OF_SCOPE` (Block). |
| **`guard_rail`** | - | - | Static node that returns a blocking message if scope check fails. |

### 2. Context & Routing Layer
| Node Name | Logic / Class | Prompt ID | Purpose |
| :--- | :--- | :--- | :--- |
| **`gather_context`** | Retrieval | - | Fetches RAG documents and user profile data to populate state. |
| **`control_decision`** | `ControlDecision` | `controller` | **The Brain.** Decides the next step (`execution_mode`). Routes to research, tools, or conversation. |

### 3. Preparation & Research Layer
| Node Name | Logic / Class | Prompt ID | Purpose |
| :--- | :--- | :--- | :--- |
| **`research_gate`** | `ResearchGate` | `pipeline.research_gate` | Decides if external information is needed. |
| **`research_collect`** | Search Tool | `tools.deep_research` | Executes search queries if gate is open. |
| **`synthesize`** | `FactSynthesizer` | `pipeline.synthesize` | Condenses research results into `verified_notes`. |
| **`inspiration_gate`** | `InspirationGate` | `pipeline.inspiration_gate` | Check if visual/creative inspiration is needed. |
| **`inspiration_collect`** | Search Tool | - | Searches visual platforms (Pinterest/Behance) for references. |
| **`extract_patterns`** | `PatternExtractor` | `pipeline.patterns` | Analyzes visual samples to extract `design_patterns`. |

### 4. Communication & Chitchat
| Node Name | Logic / Class | Prompt ID | Purpose |
| :--- | :--- | :--- | :--- |
| **`conversation`** | `LLMs` | `conversation.respond` | Handles small talk not requiring tools. |
| **`task_clarify`** | `IntentClarifier` | `intent.clarify` | Asks clarifying questions when intent is ambiguous. |

### 5. Execution & Generation Layer
| Node Name | Logic / Class | Prompt ID | Purpose |
| :--- | :--- | :--- | :--- |
| **`build_prompt`** | `PromptBuilder` | - | Compiles the final system prompt from `PromptSpec`. |
| **`generate_node`** | `LLMs` | `hooks.generate` OR `media.generate_image` | Generates the final content (Text or Image) using the built prompt. |
| **`run_tools`** | `ToolNode` | `tool.*` | Executes agent tools (e.g., `generate_image`, `analyze_image`). |
| **`qa_gate`** | `QualityGate` | `pipeline.qa` | Reviews the generated output against requirements. |

### 6. Memory & Persistence Layer
| Node Name | Logic / Class | Prompt ID | Purpose |
| :--- | :--- | :--- | :--- |
| **`store_answer`** | - | - | Standardizes the final response format. |
| **`persist`** | - | - | Saves the state to the checkpointer. |
| **`rate_memory`** | `MemoryRater` | `memory.extract` | Extracts organic memories from the turn. **(Fixed to run in all modes)** |
| **`summarize`** | `LLMs` | `memory.summarize` | Summarizes the conversation if it exceeds token limits. |

---

## Detailed Logic Flows

### A. The Control Loop
The `control_decision` node is unique. It can loop the graph back to itself after completing a sub-phase (like research).
- **Start** -> `gather_context` -> `control_decision`
- **If Research Needed**: `control_decision` -> `research_gate` -> `research_collect` -> `synthesize` -> **LOOP BACK** to `control_decision`.
- **Why?** The planner sees the new `verified_notes` in the state and decides if it has enough info to proceed to `EXECUTE` or needs more.

### B. The Execution Pipeline
Once `control_decision` signals `EXECUTE` mode:
1.  **`build_prompt`**: Dynamically assembles a system prompt based on `confirmed_intent`.
    - If `IMAGE_GENERATION`: Uses `media.generate_image`.
    - If `SOCIAL_POST`: Uses `social.generate_post` (restored via `hooks.generate`).
2.  **`generate_node`**: Calls the model with the compiled prompt.
3.  **`run_tools`**: If the model calls a tool, it executes here and returns to `generate_node` (ReAct pattern).
4.  **`qa_gate`**: Final check. If it fails, `store_answer` updates state with "QA Failed" message, effectively asking the user to retry or clarifying.

### C. Organic Memory
The `rate_memory` node runs at the end of *every* interactive turn (now that the gate is relaxed).
1.  It takes the `conversation_text`.
2.  Calls `memory.extract` prompt.
3.  Validates extracted keys against the `MemoryRater` allowlist (Domain specific).
4.  Stores valid memories in `organic_memory`.

---

## Prompt File Mapping

| Call ID | Prompt File(s) |
| :--- | :--- |
| `guard.scope` | `prompts/system/guard.scope.md` |
| `controller` | `prompts/default/controller.md` |
| `intent.clarify` | `prompts/default/intent_clarify.md` |
| `conversation.respond` | `prompts/default/conversation.md` |
| `pipeline.research_gate` | `prompts/default/pipeline/gates.research.md` |
| `pipeline.inspiration_gate` | `prompts/default/pipeline/gates.inspiration.md` |
| `pipeline.synthesize` | `prompts/default/pipeline/processors.synthesize.md` |
| `pipeline.patterns` | `prompts/default/pipeline/processors.patterns.md` |
| `hooks.generate` | `prompts/shared/system_base.md`, `prompts/components/hook.md` |
| `pipeline.qa` | `prompts/default/pipeline/gates.qa.md` |
| `memory.extract` | `prompts/default/memory_extract.md` |
