# The day cycle

```mermaid
flowchart LR
    subgraph am["morning: ticks 0-5"]
        direction TB
        a1["dawn: everybody wakes up<br/>and decides"]:::llm
        a2["decide when triggered"]:::llm
        a3["speak in conversations"]:::llm
        a1 --> a2 --> a3
    end
    subgraph pm["afternoon: ticks 6-11"]
        direction TB
        b1["decide when triggered"]:::llm
        b2["speak in conversations"]:::llm
        b1 --> b2
    end
    subgraph ev["evening: ticks 12-17"]
        direction TB
        c1["decide when triggered"]:::llm
        c2["speak in conversations"]:::llm
        c1 --> c2
    end
    subgraph ni["night: ticks 18-23"]
        direction TB
        d1["tick 18: one reflect call per NPC"]:::llm
        d2["affinity_day_NN.json"]:::data
        d3["walk home, sleep: no LLM call"]:::code
        d1 --> d2 --> d3
    end
    am --> pm --> ev --> ni
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

With the default `ticks_per_day = 24`, a day is four periods of 6 ticks and a tick is one hour.
In the three waking periods, only NPCs with a trigger make a `decide` call, and only conversations make `speak` calls.
`reflect` happens once per NPC, on the first tick of the night; the rest of the night costs nothing. Tasks are cut at nightfall.

Sources: `world/clock.py`, `sim/night.py`, `sim/engine.py`, `sim/reflecting.py`, `models/content.py`
