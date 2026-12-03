# Memory: how it is written

```mermaid
flowchart LR
    subgraph src["Who stores what (kind, importance)"]
        own["own actions, walks<br/>own_action 2"]:::code
        see["witness: moves, tasks 2<br/>a noticed whisper 4<br/>a neglected duty 5"]:::code
        talk["a conversation, once at its end,<br/>as a summary: heard 5, conversation 4"]:::code
        rum["it brought a new fact: heard 8,<br/>whispered 9"]:::code
        over["overheard: at most 2 lines,<br/>news 6 or own name 6"]:::code
        all["a line said to everyone:<br/>heard 5 (6 if news),<br/>never an interruption"]:::code
        start["starting facts<br/>background 8"]:::code
    end
    rem["remember<br/>sim/perception.py<br/>keeps the seeds its words speak of"]:::code
    dup{"same content<br/>already known?"}:::code
    add["new MemoryEntry<br/>m1, m2, ..."]:::state
    ref["refresh: new tick, highest<br/>importance, merged seeds"]:::state
    ev["memory_added or<br/>memory_refreshed"]:::data
    tr["importance >= 7:<br/>pending Trigger"]:::code
    own & see & talk & rum & over & all & start --> rem --> dup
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
A bystander keeps nothing of lines that tell it nothing new. Overhearing one's own name counts 6: worth remembering, not an interruption.
A memory keeps a seed only if its content still speaks of the fact (enough of the fact's keywords, see diagram 10).
An identical memory is refreshed instead of repeated, and never interrupts twice. With `--embeddings`, its vector is computed here.

Sources: `sim/perception.py`, `sim/speech.py`, `sim/situation.py`, `sim/activities.py`, `sim/walking.py`, `sim/duties.py`, `agents/memory.py`, `models/memory.py`
