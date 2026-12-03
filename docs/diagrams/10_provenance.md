# Provenance: the path of a starting fact

```mermaid
flowchart TB
    fact["starting fact: seed_1, seed_2, ...<br/>known by a few people"]:::data
    mem["MemoryEntry<br/>seed_ids"]:::state
    ref["reflect call<br/>because_memory_ids"]:::llm
    inten["Intention<br/>seed_ids, exposed_seed_ids"]:::state
    dec["decide call<br/>intention_id, triggers"]:::llm
    act["action<br/>of_decision, carried_seeds"]:::code
    spk["speak call<br/>because_memory_ids"]:::llm
    fact -- "give_facts" --> mem
    mem -- "cited" --> ref --> inten
    inten -- "served" --> dec
    mem -- "trigger" --> dec
    dec --> act
    act -- "talk_to" --> spk
    mem -- "cited" --> spk
    spk -- "hearers, same seed_ids" --> mem
    act -- "witnesses, same seed_ids" --> mem
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Every starting fact is a seed. Its id travels through memories: a line carries the seeds of the memories its speaker cites, so each intention, action and line can be traced back.
A memory or a line keeps a seed only if its words still speak of the fact: at least 30% of the fact's keywords (2 at least), compared by their first 5 letters (`still_mentioned`). Without this check, summaries and walks seen in passing carried every seed behind them, and after two days every line carried the first fact (376 of 407 in a pilot), whatever it said.
The spread of a fact (`facts` in summary.json) is the first memory of each NPC that carries its seed and comes from words.
Routine actions (`go_to`, `do_task`) pass a seed on only if they serve a seeded intention; otherwise the whole village would soon be marked.
Not traced: the situation everybody knows, influence through opinion notes, a line whose memories the model did not cite, or a fact retold in other words (an LLM judge is planned for that).

Sources: `sim/situation.py`, `sim/perception.py`, `sim/speech.py`, `sim/conversation.py`, `sim/deciding.py`, `agents/provenance.py`, `agents/reflection.py`, `recording/metrics.py`
