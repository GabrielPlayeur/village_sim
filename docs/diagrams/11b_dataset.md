# Data pipeline: from calls to a dataset

```mermaid
flowchart LR
    calls["calls.jsonl of many runs<br/>long full prompts"]:::data
    ev["events.jsonl<br/>outcome of each action"]:::data
    filt["scripts/rerender.py<br/>valid calls only, no test village"]:::code
    ren["render(task, context, style)<br/>short prompt, same context"]:::code
    ds["data/*.jsonl<br/>messages + outcome"]:::data
    more["more filters: loops, repetitions,<br/>out of character (planned)"]:::planned
    train["LoRA training<br/>(planned)"]:::planned
    ev2["interviews of each model on<br/>held-out scenarios (planned)"]:::planned
    calls --> filt --> ren --> ds
    ev --> filt
    ds -.-> more -.-> train -.-> ev2
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

`calls.jsonl` keeps the context of each call, so a call made with the long `full` prompt can be rewritten with the `short` one for the student, without running the model again.
Only the `full` style lists the legal actions: a student trained on `short` must learn the rules. `outcome` lets training drop illegal actions.
Interviews are kept out of this dataset. Held-out content is declared in `config/splits.yaml`; runs of test villages are refused unless `--allow-test` is given. Grey steps are not written yet.

Sources: `scripts/rerender.py`, `agents/prompts/`, `models/records.py`, `config/splits.yaml`, `docs/plan.md`
