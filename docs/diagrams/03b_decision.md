# From a decide call to an outcome

```mermaid
flowchart LR
    trig["triggers: missed, invited, important_memory,<br/>plan_slot, arrival, activity_ended"]:::code
    ask["decide call<br/>DecideOutput: reason + action"]:::llm
    q1{"output valid<br/>after 1 retry?"}:::code
    q2{"check: legal in the<br/>state it saw?"}:::code
    q5{"with companions?"}:::code
    inv["each companion is asked,<br/>same round, with the reason"]:::llm
    q6{"anyone accepts?"}:::code
    q3{"drawn into a talk,<br/>or taken along?"}:::code
    q4{"still possible<br/>at its turn?"}:::code
    ok["executed<br/>continue, go_to, talk_to, do_task"]:::state
    fb["fallback<br/>imposed rest, 1 tick"]:::state
    ill["illegal<br/>imposed rest, 1 tick"]:::state
    keep["interrupted<br/>keep activity, else free"]:::state
    conf["conflict<br/>keep activity, else<br/>decide again (missed)"]:::state
    log["action event<br/>outcome, reason, call_id, seeds"]:::data
    trig --> ask --> q1
    q1 -- no --> fb
    q1 -- yes --> q2
    q2 -- no --> ill
    q2 -- yes --> q5
    q5 -- yes --> inv --> q6
    q6 -- yes --> ok
    q6 -- no --> conf
    q5 -- no --> q3
    q3 -- yes --> keep
    q3 -- no --> q4
    q4 -- no --> conf
    q4 -- yes --> ok
    fb & ill & keep & conf & ok --> log
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Each action is checked twice. If it was impossible in the state the model saw, it is `illegal` and the model's fault; if someone acted first, it is a `conflict`, and a free NPC is asked again in the same tick with the reason (`missed`).
Requests with companions are settled first. A companion who already chose the same with the asker is not asked; any other answer than a joint action with the asker is a no, and is carried out as answered.
An unknown `intention_id` is dropped and counted, without cancelling the action. An imposed rest has `is_chosen = False`: nobody sees it or remembers it.

Sources: `sim/deciding.py`, `world/actions.py`, `llm/caller.py`, `llm/parsing.py`, `models/llm_io.py`
