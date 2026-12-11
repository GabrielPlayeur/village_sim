# Data pipeline: what a run writes

```mermaid
flowchart LR
    run["python -m village.run<br/>one event file"]:::code
    ev["events.jsonl<br/>everything that happened"]:::data
    calls["calls.jsonl<br/>context, prompt, output"]:::data
    snap["snapshots/<br/>world state, affinity per day"]:::data
    cfg["config.json, run.json<br/>all it takes to rerun"]:::data
    bs["build_summary<br/>metrics, behaviour, gatherings"]:::code
    summ["summary.json"]:::data
    res["--resume: recover_logs,<br/>replay from tick 0"]:::code
    comp["scripts/compare_runs.py<br/>how much do runs diverge?"]:::code
    view["src/village/visual_replay<br/>graphic replay"]:::code
    run --> ev & calls & snap & cfg
    ev & calls --> bs --> summ
    ev & calls & cfg --> res
    ev & snap & cfg & summ --> comp
    ev --> view
    snap & cfg & summ --> view
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Both logs are written and flushed as the run goes. Metrics are computed from them alone, so even a crashed run has a `summary.json`.
Resuming starts again at tick 0 and answers from `calls.jsonl`; `EventLog` checks that every logged event happens again.
The graphic replay reads `events.jsonl` for the story, the start snapshot for the villager sheets, and
`config.json`, `run.json` and `summary.json` for the run list. It never runs the engine.

Sources: `run.py`, `visual_replay/story.py`, `visual_replay/npc_data.py`, `visual_replay/run_data.py`, `sim/engine.py`, `recording/*.py`, `llm/caller.py`, `scripts/compare_runs.py`, `docs/plan.md`
