# The map

```mermaid
flowchart TB
    farm["farm<br/>Joss, farmer<br/>works and sleeps"]:::state
    bakery["bakery<br/>Bram, baker; Pip, apprentice<br/>work and sleep"]:::state
    post["guard_post<br/>Hilda, guard<br/>works and sleeps"]:::state
    tavern["tavern (center)<br/>Mara, tavern keeper<br/>works and sleeps"]:::code
    h1["house_1<br/>Isolde, villager<br/>sleeps"]:::state
    h2["house_2<br/>Osric, villager<br/>sleeps"]:::state
    h3["house_3<br/>Tom, villager<br/>sleeps"]:::state
    farm --- tavern
    bakery --- tavern
    post --- tavern
    tavern --- h1
    tavern --- h2
    tavern --- h3
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

A star: every place is one step from the tavern, so going from one leaf to another passes by it. A walk takes one tick, whatever its length; the people at the tavern see the walker pass by.
Roles with a workplace sleep there; villagers have no fixed workplace and sleep in their own house.
This is the cast of `config/events/rumor.yaml`. Another event fills the same slots with other people.

Sources: `config/world.yaml`, `config/roles.yaml`, `config/events/rumor.yaml`, `world/graph.py`
