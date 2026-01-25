# 📊 Logic Flow Diagrams

This document visualizes the core logic flows of the Social Media Agent (SMA). These diagrams are essential for understanding how the system maintains state, enforces security, and learns from interactions.

---

## 1. The "Traffic Light" State Machine
This diagram shows how a user message is processed and how the agent transitions between modes.

```mermaid
graph TD
    User([User Message]) --> Entry[scope_node]
    Entry --> Verdict{Scope Check}
    
    Verdict -- Out of Scope --> Blocked[guard_rail]
    Verdict -- In Scope --> Brain[control_decision]
    
    Brain -- "Missing Info" --> Red[MODE: COLLECTING]
    Red --> Question[Clarify/Search]
    Question --> User
    
    Brain -- "Ready to Plan" --> Yellow[MODE: PROPOSE]
    Yellow --> Plan[Show Plan]
    Plan --> User
    
    User -- "CONFIRM" --> Green[MODE: EXECUTE]
    Green --> Pipeline[Linear Pipeline]
    
    subgraph "Execution Pipeline (Async)"
        Pipeline --> P1[build_prompt]
        P1 --> P2[generate]
        P2 --> P3[run_tools]
        P3 -- "if Tool needed" --> P2
        P2 --> P4[persist]
    end
    
    P4 --> Learn[rate_memory_node]
    Learn --> Success([Task Complete])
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
