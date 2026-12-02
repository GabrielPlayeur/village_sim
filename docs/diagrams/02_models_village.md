# Core data models: the village and its state

```mermaid
classDiagram
    direction LR
    class Character:::data {
        id, name, age, role
        sociability 0 to 1
        traits 2 to 3
        speech_style, goals, secret
        backstory, routine, knowledge_limits
    }
    class Relationship:::data {
        affinity -5 to 5
        note
    }
    class Village:::data {
        seed, split
        residents
        relationships
    }
    class WorldState:::state {
        tick, world, graph, clock
        situation
        npcs, talking
        at(location)
    }
    class NpcState:::state {
        location, home, role
        pending_triggers, paused, today
        agreement, last_reflection
        active_intentions
        plan_slot(tick)
    }
    class Activity:::state {
        type go_to talk_to task sleep
        location, start_tick, duration
        task, task_kind
        destination, companions
        intention_id, seed_ids, is_chosen
    }
    class Trigger:::state {
        type, detail
        npc, memory_id
    }
    class Opinion:::state {
        affinity -5 to 5
        note
    }
    Village "1" *-- "many" Relationship
    Village ..> Character : casts
    WorldState "1" *-- "many" NpcState
    NpcState --> Character : card
    NpcState *-- "0..1" Activity
    NpcState *-- "many" Trigger
    NpcState *-- "many" Opinion
    Relationship ..> Opinion : initial_state
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Green models come from YAML files and never change during a run. Amber ones are the live state.
`Relationship` is how a character feels at the start; `initial_state` copies it into an `Opinion`, which only the nightly reflection changes.
`WorldState` and `NpcState` are dataclasses (they hold behaviour); the others are Pydantic models.

Sources: `models/village.py`, `models/activity.py`, `models/social.py`, `world/state.py`
