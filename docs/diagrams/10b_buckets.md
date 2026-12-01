# Seeded, exposed or emergent?

```mermaid
flowchart LR
    thing["an intention or an action"]:::state
    q1{"is a seed a traced cause?<br/>(seed_ids)"}:::code
    q2{"was a seed visible in the<br/>prompt? (exposed_seed_ids)"}:::code
    c1["intention: cited memories,<br/>the intention it continues"]:::code
    c2["action: the intention it serves,<br/>the memory that triggered it"]:::code
    s["seeded"]:::data
    e["exposed"]:::data
    m["emergent"]:::data
    sum["summary.json: intentions, gatherings<br/>baseline scenario: no facts"]:::data
    thing --> q1
    c1 -.-> q1
    c2 -.-> q1
    q1 -- yes --> s
    q1 -- no --> q2
    q2 -- yes --> e
    q2 -- no --> m
    s & e & m --> sum
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

`bucket_of` is the whole rule. Without the middle bucket, a model that forgets to cite its sources would look falsely emergent.
Gatherings get a bucket too, from the seeds of the lines, plan intentions and moves behind them (`gathering_metrics`).
Exposure grows with time, so the `baseline` scenario is the clean reference: without facts, everything is emergent.

Sources: `models/provenance.py`, `agents/provenance.py`, `recording/common.py`, `recording/metrics.py`, `recording/gatherings.py`, `config/scenarios/baseline.yaml`
