# Memory: how it is read

```mermaid
flowchart LR
    store["MemoryStore<br/>of one NPC"]:::state
    qd["decide query: place name, people<br/>present, trigger details,<br/>active intentions"]:::code
    qs["speak query: partner (or audience),<br/>topic, last line, active intentions<br/>(not this tick's spoken lines)"]:::code
    score["score = 0.98^age + importance/10 + relevance<br/>(background: age 0)<br/>x 0.5 if own_action"]:::code
    top["retrieve: top_k = 8,<br/>then chronological"]:::code
    rs["reflect: all since last_reflection,<br/>40 most important"]:::code
    always["always added: opinions, active intentions,<br/>where absent people were last seen<br/>decide: plan_slot"]:::state
    dc["DecideContext"]:::llm
    sc["SpeakContext"]:::llm
    rc["ReflectContext"]:::llm
    store --> score
    qd --> score
    qs --> score
    score --> top
    top --> dc
    top --> sc
    store --> rs --> rc
    always --> dc & sc & rc
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

`age` is in ticks. `relevance` is the share of the query's keywords found in the memory (`keyword_overlap`), or a cosine with `--embeddings`. The three weights are 1.0 by default; `--normalize-memory` first stretches each part to 0..1 over the candidates.
Interviews use the same score with the question as the query, and 15 memories. Reflection does not use the score: it reads the whole day, up to `reflect_memory_limit`.
People elsewhere are listed with their opinion and where they were last seen ("Last seen at the bakery, 2h ago", or "leaving for the farm" if seen walking away); someone with affinity 0 and never seen is left out. Without it, NPCs searched the whole village for each other. Reflect lists everybody, but has no plan slot. Speak shows memory ids, so that a line can cite what it passes on.

Sources: `agents/contexts.py`, `sim/perception.py` (`see_each_other`), `sim/walking.py`, `agents/retrieval.py`, `agents/embedding.py`, `models/content.py` (`RetrievalSettings`, `SimSettings`)
