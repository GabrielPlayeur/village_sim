# Village builder

```mermaid
flowchart LR
    pool["config/characters/pool/<br/>Character: role, traits, sociability"]:::data
    roles["config/roles.yaml<br/>Role: slots, sleeps_at"]:::data
    cast["draw the cast<br/>one card per slot (planned)"]:::planned
    house["assign a house to roles with<br/>sleeps_at own_house (planned)"]:::planned
    rules["trait rules + noise: a score<br/>for each directed pair (planned)"]:::planned
    prior["role priors: baker and apprentice<br/>tied, keeper knows all (planned)"]:::planned
    count["sociability: number of<br/>strong ties (planned)"]:::planned
    ties["strong ties 3 to 5, then mild ties 0 to 2<br/>and their notes (planned)"]:::planned
    file["config/villages/*.yaml<br/>Village: residents, relationships"]:::data
    pool --> cast
    roles --> cast
    cast --> house -.-> file
    cast --> rules --> ties
    cast --> count --> ties
    prior --> ties
    ties -.-> file
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

The grey part is not in this code yet: generating the cast and the relationships is developed separately. Today `config/villages/default.yaml` is a ready-made file.
The contract is `models/village.py`: any file that fits `Village`, whoever writes it, can feed the engine.
The grey steps describe the generation code as it stands outside of this branch, and may change.

Sources: `models/village.py`, `config/roles.yaml`, `config/characters/pool/`, `config/villages/default.yaml`; grey part: the unmerged generation code (`src/village/building/`, `config/relationship_rules.yaml`)
