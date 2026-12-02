# Modules of the tick loop

```mermaid
flowchart LR
    engine["engine<br/>run_ticks, run_tick"]:::code
    subgraph simf["sim/"]
        situation["situation<br/>give_facts, before tick 0"]:::code
        triggers["triggers<br/>collect"]:::code
        deciding["deciding<br/>decide_step"]:::code
        activities["activities<br/>start_activity,<br/>finish_due_activities"]:::code
        conversation["conversation<br/>run_conversations"]:::code
        speech["speech<br/>spread_words"]:::code
        night["night<br/>run_night_tick"]:::code
        reflecting["reflecting<br/>reflect_step"]:::code
        perception["perception<br/>remember, witness"]:::code
        walking["walking<br/>set_off, walk_on"]:::code
        duties["duties<br/>notice_neglected_duties"]:::code
    end
    controller["agents/controller<br/>LLMController"]:::llm
    eventlog["recording/event_log<br/>EventLog"]:::data
    engine --> situation & triggers & deciding & activities & conversation & night & walking & duties
    deciding --> walking
    night --> reflecting
    conversation --> speech
    deciding & situation & speech & activities & walking & duties --> perception
    deciding & conversation & reflecting -- "Simulation.controller" --> controller
    perception -- "Simulation.events" --> eventlog
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

`run_ticks` gives the starting facts once; then `run_tick` calls one function per step. Everything that enters an NPC's memory goes through `remember` or `witness`.
The three steps that need a model only see the `Controller` interface, so a human player could implement it later.
Most `sim/` modules also write events; only the arrow from `perception` is drawn.

Sources: `sim/*.py`, `agents/controller.py`, `recording/event_log.py`
