# Core data models: mind and records

```mermaid
classDiagram
    direction LR
    class MemoryEntry:::state {
        id, tick, kind, content
        source, importance 1 to 10
        seed_ids, rumor_id
    }
    class Rumor:::state {
        id, seed_id
        original_text
    }
    class RumorVersion:::state {
        rumor_id, holder, text
        learned_from, via, tick
    }
    class Intention:::state {
        id, npc, text, day, active
        because_memory_ids
        seed_ids, exposed_seed_ids
    }
    class PlanSlot:::state {
        day, start_tick, end_tick
        location, activity
        with_npc, intention_id
    }
    class DecideContext:::llm {
        situation, present, absent
        memories
        triggers, activity
        intentions, plan_slot
        legal_actions
    }
    class SpeakContext:::llm {
        situation, partner, bystanders
        transcript, turns_left, topic
        memories, intentions, rumors
    }
    class ReflectContext:::llm {
        situation, memories, people
        intentions, locations
    }
    class InterviewContext:::llm {
        situation, people, memories
        intentions, plan, question
    }
    class CallRecord:::data {
        call_id, task, npc, tick
        context, messages
        raw_output, parsed_output
        valid, errors, whisper
    }
    class Event:::data {
        seq, tick, type
        actors, payload
    }
    Rumor "1" <-- "many" RumorVersion
    MemoryEntry ..> Rumor : rumor_id
    Intention ..> MemoryEntry : because_memory_ids
    PlanSlot ..> Intention : intention_id
    DecideContext o-- MemoryEntry
    SpeakContext o-- MemoryEntry
    ReflectContext o-- MemoryEntry
    CallRecord *-- DecideContext : context
    CallRecord *-- SpeakContext : context
    CallRecord *-- ReflectContext : context
    InterviewContext o-- MemoryEntry
    CallRecord *-- InterviewContext : context
    Event ..> CallRecord : call_id
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Pink models are everything a prompt is made of. They are saved whole inside `CallRecord`, which is why prompts can be rebuilt later.
Ids link the chain: a plan slot names an intention, the intention cites memories, a memory names a rumor and its seeds.
`action`, `utterance` and `reflect` events carry the `call_id` of the call that produced them.

Sources: `models/memory.py`, `models/social.py`, `models/contexts.py`, `models/records.py`
