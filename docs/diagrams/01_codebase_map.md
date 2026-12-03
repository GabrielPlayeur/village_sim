# Codebase map

```mermaid
flowchart LR
    scripts["scripts/<br/>rerender<br/>compare_runs"]:::code
    run["run.py<br/>(entry point)"]:::code
    cfg["config.py<br/>library.py"]:::code
    subgraph village["src/village/"]
        itv["interview.py, interviews/<br/>questions, session, report"]:::code
        sim["sim/<br/>engine, simulation<br/>triggers, deciding<br/>activities, conversation<br/>speech, perception<br/>walking, duties<br/>situation, night, reflecting"]:::code
        agents["agents/<br/>controller, contexts<br/>memory, retrieval<br/>embedding, reflection<br/>provenance"]:::code
        prompts["agents/prompts/<br/>decide, speak, reflect<br/>summarize, narrate, interview, sections"]:::code
        world["world/<br/>state, clock<br/>graph, actions"]:::code
        llm["llm/<br/>caller, client, build<br/>openai_compat, mock<br/>parsing, budget"]:::llm
        recording["recording/<br/>event_log, call_log<br/>run_dir, resume<br/>summary, metrics<br/>behaviour, gatherings<br/>common, report"]:::data
        models["models/<br/>village, content<br/>activity, memory<br/>social, contexts<br/>llm_io, records<br/>provenance, options<br/>interview, base"]:::state
    end
    itv --> agents
    itv --> llm
    run --> cfg
    run --> sim
    run --> llm
    run --> recording
    scripts --> prompts
    sim --> agents
    sim --> world
    sim --> llm
    sim --> recording
    agents --> prompts
    agents --> llm
    agents <--> world
    llm --> recording
    cfg --> world
    prompts --> models
    recording --> models
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Arrows mean "imports". Almost every package also imports `models/`; only two of those arrows are drawn.
`sim/` is the tick loop, `agents/` is what one NPC knows and how it thinks, `world/` is the physical village, `llm/` talks to models, `interviews/` questions the NPCs of a finished run, `recording/` writes and reads the logs.
`world/` and `agents/` import each other: `world/state.py` holds each NPC's `MemoryStore`. `errors.py` is left out.

Sources: all import statements under `src/village/`, checked against the pydeps graph `export/imports.svg`
