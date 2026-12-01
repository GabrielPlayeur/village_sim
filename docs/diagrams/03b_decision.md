# From a decide call to an outcome

```mermaid
flowchart LR
    trig["triggers: important_memory,<br/>plan_slot, arrival, activity_ended"]:::code
    ask["decide call<br/>DecideOutput: reason + action"]:::llm
    q1{"output valid<br/>after 1 retry?"}:::code
    q2{"check: legal in the<br/>state it saw?"}:::code
    q3{"already drawn into<br/>a conversation?"}:::code
    q4{"still possible<br/>at its turn?"}:::code
    ok["executed<br/>continue, go_to, talk_to, do_task"]:::state
    fb["fallback<br/>imposed rest, 1 tick"]:::state
    ill["illegal<br/>imposed rest, 1 tick"]:::state
    keep["interrupted or conflict<br/>keep activity, else rest"]:::state
    log["action event<br/>outcome, reason, call_id, seeds"]:::data
    trig --> ask --> q1
    q1 -- no --> fb
    q1 -- yes --> q2
    q2 -- no --> ill
    q2 -- yes --> q3
    q3 -- yes --> keep
    q3 -- no --> q4
    q4 -- no --> keep
    q4 -- yes --> ok
    fb & ill & keep & ok --> log
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Each action is checked twice. If it was impossible in the state the model saw, it is `illegal` and the model's fault; if someone acted first, it is a `conflict`.
An unknown `intention_id` is dropped and counted, without cancelling the action.
An imposed rest has `is_chosen = False`: nobody sees it or remembers it. Whether a task makes sense is not judged by the engine.

Sources: `sim/deciding.py`, `world/actions.py`, `llm/caller.py`, `llm/parsing.py`, `models/llm_io.py`
