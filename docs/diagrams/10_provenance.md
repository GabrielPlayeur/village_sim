# Provenance: the path of a starting fact

```mermaid
flowchart TB
    fact["starting fact: seed_1, seed_2, ...<br/>known by a few people"]:::data
    mem["MemoryEntry<br/>seed_ids"]:::state
    rum["RumorVersion<br/>spread tree"]:::state
    ref["reflect call<br/>because_memory_ids"]:::llm
    inten["Intention<br/>seed_ids, exposed_seed_ids"]:::state
    dec["decide call<br/>intention_id, triggers"]:::llm
    act["action<br/>of_decision, carried_seeds"]:::code
    spk["speak call<br/>mentions_rumor"]:::llm
    fact -- "give_facts" --> mem
    fact -- "via start" --> rum
    mem -- "cited" --> ref --> inten
    inten -- "served" --> dec
    mem -- "trigger" --> dec
    dec --> act
    act -- "talk_to" --> spk
    rum -- "retold" --> spk
    spk -- "hearers, same seed_ids" --> mem
    act -- "witnesses, same seed_ids" --> mem
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Every starting fact is a seed. Its id travels through memories, and a hearer new to the fact gets its own `RumorVersion`, so each intention and action can be traced back.
Routine actions (`go_to`, `do_task`) pass a seed on only if they serve a seeded intention; otherwise the whole village would soon be marked.
Not traced: the situation everybody knows, influence through opinion notes, or a line whose fact the model did not tag.

Sources: `sim/situation.py`, `sim/perception.py`, `sim/speech.py`, `sim/conversation.py`, `sim/deciding.py`, `agents/provenance.py`, `agents/reflection.py`, `agents/rumors.py`
