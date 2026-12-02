# Memory: how it is read

```mermaid
flowchart LR
    store["MemoryStore<br/>of one NPC"]:::state
    qd["decide query: place name, people<br/>present, trigger details"]:::code
    qs["speak query: partner, topic, last line<br/>(not this tick's spoken lines)"]:::code
    score["score = 0.98^age + importance/10 + relevance<br/>x 0.5 if own_action"]:::code
    top["retrieve: top_k = 8,<br/>then chronological"]:::code
    rs["reflect: all since last_reflection,<br/>40 most important"]:::code
    always["always added: opinions, active intentions<br/>decide: plan_slot"]:::state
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

`age` is in ticks. `relevance` is the share of the query's keywords found in the memory (`keyword_overlap`), or a cosine with `--embeddings`. The three weights are 1.0 by default.
Interviews use the same score with the question as the query, and 15 memories. Reflection does not use the score: it reads the whole day, up to `reflect_memory_limit`.
Opinions about people elsewhere are left out when the affinity is 0. Reflect lists everybody, but has no plan slot. Speak shows memory ids, so that a line can cite what it passes on.

Sources: `agents/contexts.py`, `agents/retrieval.py`, `agents/embedding.py`, `models/content.py` (`RetrievalSettings`, `SimSettings`)
