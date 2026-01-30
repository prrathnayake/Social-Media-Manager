# 📊 Logic Flow Diagrams
 
This document visualizes the core logic flows of the Social Media Agent (SMA). These diagrams are essential for understanding how the system maintains state, enforces security, and learns from interactions.
 
---
 
## 1. The Deep Thinking Architecture
This diagram shows the autonomous Context and Planning loops that drive the agent's cognition.
 
```mermaid
graph TD
    User([User Message]) --> Entry[scope_node]
    Entry --> Verdict{Scope Check}
    Verdict -- Out of Scope --> Guard[guard_rail]
    
    Verdict -- In Scope --> ContextLoop
    
    subgraph ContextLoop ["Phase I: Context Gathering"]
        Verify{Enough Info?}
        Verify -- No --> Tool[Context Tools]
        Tool --> Verify
        Verify -- Yes --> Report[Generate Context Report]
    end
    
    Report --> PlanningLoop
    
    subgraph PlanningLoop ["Phase II: Planning"]
        Classify[Classify Task] --> Draft[Draft Plan]
        Draft --> Critic{Critique}
        Critic -- Reject --> Draft
        Critic -- Approve --> Finalize[Finalize Plan]
    end
    
    Finalize --> ExecLoop
    
    subgraph ExecLoop ["Phase III: Execution"]
        Gen[Generate Content] --> Check{Tool Call?}
        Check -- Yes --> RunTools[Execute Tools]
        RunTools --> Gen
        Check -- No --> QA[QA Gate]
    end
    
    QA --> Persist[Save State]
    Persist --> End([Task Complete])
```
 
---
 
## 2. Intelligence Gateway (`run_llm`)
This describes the internal logic of the central `run_llm` gateway used for every AI interaction.
 
```mermaid
sequenceDiagram
    participant Caller as Calling Node/Tool
    participant Gateway as llm_controller.run_llm
    participant Guard as UsageGuard
    participant DB as Log/Audit
    participant LLM as OpenAI Engine
    
    Caller->>Gateway: call_id, variables, messages
    
    Gateway->>Guard: check_limit(unit)
    Note over Guard: Checks user tier & remaining tokens
    Guard-->>Gateway: OK / QuotaExceeded
    
    Gateway->>Gateway: Select Model (T0/T1/T2)
    Gateway->>Gateway: PromptBuilder.build()
    
    Gateway->>LLM: ainvoke(payload)
    LLM-->>Gateway: AIMessage
    
    Gateway->>Gateway: No-Clarify Guardrail
    Note over Gateway: Checks if "?" exists when info is resolved
    
    Gateway->>DB: write_log(audit_data)
    Note over DB: data/llm_gateway.log
    
    Gateway-->>Caller: (AIMessage, meta)
```
 
---
 
## 3. The Memory Knowledge Loop
How knowledge flows from the outside world into the agent's long-term intelligence.
 
```mermaid
graph LR
    subgraph "Passive Learning (Bottom-Up)"
        Turn[Execution Turn] --> Rater[MemoryRater]
        Rater --> Validation{Valid & Stable?}
        Validation -- Yes --> SQLite[(Organic Memory DB)]
    end
    
    subgraph "Explicit Learning (Top-Down)"
        Admin([User /ingest]) --> Embed[OpenAI Embeddings]
        Embed --> FAISS[(Vector Store)]
    end
    
    subgraph "Retrieval Loop"
        Input[New Question] --> Assembly[Context Assembler]
        FAISS -- "Semantics" --> Assembly
        SQLite -- "Facts" --> Assembly
        Assembly --> Prompt[Final System Prompt]
    end
```
