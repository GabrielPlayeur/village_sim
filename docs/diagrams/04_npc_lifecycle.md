# NPC lifecycle

```mermaid
stateDiagram-v2
    direction TB
    state "Deciding: decide call" as Deciding
    state "Doing a task: 1 to 8 ticks" as Task
    state "Travelling: go_to, 1 tick" as Travel
    state "In conversation: talk_to, 1 tick" as Talk
    state "Reflecting: reflect call" as Reflect
    state "Walking home: 1 edge per tick" as Walk
    state "Sleeping until dawn" as Sleep
    [*] --> Deciding
    Deciding --> Task: do_task, continue or rest
    Deciding --> Travel: go_to
    Deciding --> Talk: talk_to
    Task --> Deciding: important_memory, plan_slot, arrival
    Task --> Deciding: activity_ended
    Travel --> Deciding: activity_ended
    Talk --> Deciding: activity_ended
    Task --> Reflect: first night tick
    Travel --> Reflect: first night tick
    Talk --> Reflect: first night tick
    Reflect --> Walk: not at home
    Reflect --> Sleep: already home
    Walk --> Sleep: arrived
    Sleep --> Deciding: dawn, activity_ended
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
    class Deciding,Reflect,Talk llm
    class Task,Travel,Walk,Sleep code
```

A running activity costs no LLM call: the NPC decides again only for one of the four triggers. Pink states make LLM calls.
`important_memory` needs importance >= 7. `arrival` needs |affinity| >= 3, or a person named in an active intention or the current plan slot, with a cooldown of 3 ticks.
Being talked to does not stop a task: only the initiator's activity becomes `talk_to`. Nobody is interrupted at night, but important memories are kept for dawn.

Sources: `sim/triggers.py`, `sim/activities.py`, `sim/deciding.py`, `sim/night.py`, `models/activity.py`, `models/content.py`
