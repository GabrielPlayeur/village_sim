# What the night's reflection produces

```mermaid
flowchart LR
    mem["memories since<br/>last_reflection"]:::state
    now["opinions and<br/>active intentions"]:::state
    ask["reflect call<br/>ReflectOutput"]:::llm
    val["apply_reflection<br/>drops and counts invalid ids"]:::code
    op["Opinion<br/>affinity clamped -5 to 5, note"]:::state
    it["Intention, max 3<br/>new or continued"]:::state
    pl["PlanSlot, max 5<br/>for tomorrow"]:::state
    ev["reflect event"]:::data
    t1["opinions and intentions:<br/>in every prompt"]:::code
    t2["plan_slot trigger,<br/>plan shown in decide"]:::code
    mem --> ask
    now --> ask
    ask --> val
    val --> op & it & pl & ev
    op & it --> t1
    pl --> t2
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Opinions, intentions and plans only change here: nobody has an intention or a plan before the first night.
Intentions that are not continued stop; the prompt asks to drop those done or no longer possible (without it, a confession made three times stayed an intention for five nights). A plan slot may name a place, a person and an intention; slots of one period share its ticks evenly.
If the call fails twice, opinions and intentions stay, tomorrow has no plan, and the memories wait for the next night.

Sources: `sim/reflecting.py`, `agents/reflection.py`, `agents/contexts.py`, `models/llm_io.py`, `models/social.py`
