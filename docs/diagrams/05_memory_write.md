# Memory: how it is written

```mermaid
flowchart LR
    subgraph src["Who stores what (kind, importance)"]
        own["own actions<br/>own_action 2"]:::code
        see["witness: moves, tasks 2<br/>a noticed whisper 4"]:::code
        said["own lines<br/>conversation 4"]:::code
        told["told: heard 5<br/>whispered: whispered 6"]:::code
        over["overheard 2<br/>own name in it: 8"]:::code
        rum["words carrying a new fact: overheard 6,<br/>heard 8, whispered 9"]:::code
        start["starting facts<br/>background 8"]:::code
    end
    rem["remember<br/>sim/perception.py"]:::code
    dup{"same content<br/>already known?"}:::code
    add["new MemoryEntry<br/>m1, m2, ..."]:::state
    ref["refresh: new tick, highest<br/>importance, merged seeds"]:::state
    ev["memory_added or<br/>memory_refreshed"]:::data
    tr["importance >= 7:<br/>pending Trigger"]:::code
    own & see & said & told & over & rum & start --> rem --> dup
    dup -- no --> add
    dup -- yes --> ref
    add & ref --> ev
    add --> tr
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Importance is a fixed value per kind (`DEFAULT_IMPORTANCE`), overridden in a few special cases. Starting facts are given before tick 0 and trigger no decision.
Overhearing again a fact one already knows counts 4. Overhearing one's own name counts 8, enough to react at the next tick.
An identical memory is refreshed instead of repeated, and never interrupts twice. With `--embeddings`, its vector is computed here.

Sources: `sim/perception.py`, `sim/speech.py`, `sim/situation.py`, `sim/activities.py`, `sim/deciding.py`, `agents/memory.py`, `models/memory.py`
