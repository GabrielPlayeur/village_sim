# The big picture

```mermaid
flowchart LR
    cards["characters, roles, village<br/>who lives here, who likes whom"]:::data
    sit["situation<br/>what everybody knows"]:::data
    facts["facts<br/>what some people know"]:::data
    start["starting state<br/>WorldState, memories"]:::state
    loop["the village lives on its own<br/>decide, speak, summarize, reflect, narrate"]:::llm
    mind["each NPC's story: memories,<br/>opinions, intentions"]:::state
    logs["events.jsonl, calls.jsonl,<br/>snapshots/, summary.json"]:::data
    ask["interview the NPCs<br/>same questions, start and end"]:::llm
    cards --> start
    sit --> start
    facts --> start
    start --> loop --> mind
    loop --> logs
    mind --> ask
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Everything is defined before the first tick. After that nothing comes from outside: the story is whatever the NPCs make of their starting situation.
At the end we look at two outputs: the logs and their metrics, and the answers of the NPCs to questions about what they lived through.

Sources: `config/events/`, `config.py`, `sim/situation.py`, `sim/engine.py`, `models/content.py`, `models/records.py`, `interview.py`, `interviews/session.py`
