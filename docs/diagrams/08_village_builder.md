# Event builder

```mermaid
flowchart LR
    gen["config/generation.yaml<br/>names, ages, quirks, sociability"]:::data
    roles["config/roles.yaml<br/>Role: slots, sleeps_at"]:::data
    lores["config/lores.yaml<br/>situation, facts, brief"]:::data
    lore["pick_lore<br/>drawn within the split"]:::code
    cast["draw_characters<br/>a new character per slot, a house<br/>if sleeps_at own_house"]:::code
    rules["trait rules + noise: a score<br/>for each directed pair"]:::code
    count["sociability: number of<br/>strong ties"]:::code
    ties["strong ties 3 to 5, then mild ties 0 to 2<br/>template notes, TODO from 4"]:::code
    draft["config/events/*.yaml<br/>EventFile with TODOs"]:::data
    ai["a model fills the TODOs<br/>backstory_prompt.py"]:::llm
    done["finished event<br/>build_village.py --check"]:::data
    gen --> cast
    roles --> cast
    lores --> lore --> draft
    cast --> rules --> ties
    cast --> count --> ties
    cast --> draft
    ties --> draft --> ai --> done
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

One file per event: a lore and eight new characters with their relationships. The same seed always gives the same file.
What only a writer can invent (backstories, goals, secrets, most speech styles, the notes of the strongest feelings) is written TODO; a model replaces it, following `config/backstory_instructions.md`.
The engine refuses a file that still has a TODO, unless `--allow-draft`.

Sources: `building/`, `models/event.py`, `config/generation.yaml`, `config/lores.yaml`, `config/relationship_rules.yaml`, `scripts/build_village.py`, `scripts/backstory_prompt.py`
