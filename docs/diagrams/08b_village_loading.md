# From an event file to the running village

```mermaid
flowchart LR
    file["config/events/*.yaml<br/>EventFile: lore, characters, relationships"]:::data
    lib["world, roles, traits, lores, splits<br/>load_library, check_library"]:::data
    check["check_event, todos<br/>ids, slots, houses, held-out lores, TODOs"]:::code
    houses["_name_houses<br/>house_1 becomes Tom's house"]:::code
    res["ResolvedConfig<br/>copied to config.json"]:::state
    init["initial_state"]:::code
    st["WorldState at tick 0<br/>everybody at home, opinions and situation set"]:::state
    file --> check
    lib --> check
    check --> houses --> res --> init --> st
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

A run is one event. Its texts already use names, and its facts point at character ids.
`load_config` refuses unknown ids, empty slots, drafts, and held-out lores in a training event. `check_config` then checks the star map and who knows each fact.
From `ResolvedConfig` on, the engine only sees character ids.

Sources: `config.py`, `library.py`, `models/event.py`, `world/state.py`, `recording/run_dir.py`, `config/`
