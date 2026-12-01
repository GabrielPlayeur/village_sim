# Interviews: questioning the NPCs

```mermaid
flowchart LR
    snap["snapshots/start.json and<br/>the last tick_NNNNN.json"]:::data
    q["config/interviews/*.yaml<br/>Question: id, text, about"]:::data
    state["restored_state<br/>a copy of the village"]:::state
    ctx["interview_context<br/>card, situation, opinions, intentions,<br/>plan, 15 memories"]:::code
    ask["interview call, one per phase,<br/>question and NPC"]:::llm
    ans["answers.jsonl<br/>answer, emotion, because_memory_ids"]:::data
    met["interview_metrics<br/>origin, citations, change"]:::code
    rep["report.md<br/>start and end side by side"]:::data
    judge["judge: faithful, in character,<br/>plausible (planned)"]:::planned
    snap --> state --> ctx --> ask --> ans
    q --> ctx
    ans --> met
    ans --> rep
    ans -.-> judge
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

The same model that spoke for the NPCs answers. Each question is asked alone, before the first tick and after the last one, so what the story changed is visible.
The NPCs do not remember the interview, and the run is not changed: everything is written in `interviews/` inside the run folder, apart from the training data.
Cited memories are traced like everything else: an answer is seeded, exposed or emergent.

Sources: `interview.py`, `interviews/*.py`, `agents/contexts.py`, `agents/prompts/interview.py`, `agents/provenance.py`, `models/interview.py`, `world/state.py`, `recording/event_log.py`; grey part: planned in `docs/plan.md`
