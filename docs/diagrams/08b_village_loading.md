# From a village file to the running village

```mermaid
flowchart LR
    scen["config/scenarios/*.yaml<br/>Scenario: days, seed, situation, facts"]:::data
    file["config/villages/*.yaml<br/>Village"]:::data
    lib["world, roles, traits, pool, splits<br/>load_library, check_library"]:::data
    check["_check_village, _check_split<br/>ids, slots, houses, held-out content"]:::code
    slots["_name_houses, _resolve_slots<br/>guard becomes a person"]:::code
    res["ResolvedConfig<br/>copied to config.json"]:::state
    init["initial_state"]:::code
    st["WorldState at tick 0<br/>everybody at home, opinions and situation set"]:::state
    scen --> check
    file --> check
    lib --> check
    check --> slots --> res --> init --> st
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

A run is a scenario in a village. Scenarios point at people by slot, so the same story can be played by another cast.
`load_config` refuses unknown ids, empty slots, and held-out characters or scenarios in a training village. `check_config` then checks the star map and who knows each fact.
From `ResolvedConfig` on, the engine only sees character ids.

Sources: `config.py`, `library.py`, `world/state.py`, `recording/run_dir.py`, `config/`
