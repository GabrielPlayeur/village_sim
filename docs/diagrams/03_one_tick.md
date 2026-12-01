# One waking tick, step by step

```mermaid
sequenceDiagram
    box rgb(219,234,254) Pure code
        participant E as Engine<br/>run_tick
        participant T as Triggers<br/>collect
        participant R as Retrieval<br/>decide_context
        participant P as Prompts<br/>render
        participant V as Validator<br/>parse, check
    end
    box rgb(251,207,232) LLM
        participant L as LLMCaller<br/>LLMClient
    end
    box rgb(254,243,199) NPC state
        participant M as Memory<br/>remember
    end
    box rgb(220,252,231) Logs
        participant D as Recorder<br/>EventLog, CallLog
    end
    E->>M: finish_due_activities: "I finished ..."
    E->>D: tick_started
    Note over E: at night, run_night_tick replaces all the rest
    E->>T: who must decide, and why?
    T-->>E: triggers per NPC
    E->>R: one DecideContext per triggered NPC
    R->>M: retrieve top_k memories
    R->>P: context
    P->>L: one batch of messages
    L->>V: parse_output (one retry, then fallback)
    L->>D: CallRecord
    V-->>E: check against the state each NPC saw
    Note over E: shuffle (seeded), then settle one by one
    E->>V: check again (conflict?)
    E->>D: action event with its outcome
    E->>M: _apply: move, task or talk, and witnesses
    loop up to max_turns = 4, all conversations together
        E->>R: speak_context
        R->>P: context
        P->>L: one batch of lines
        L->>D: CallRecord
        E->>M: spread_words: listener and bystanders
    end
    E->>D: snapshot every snapshot_every = 6 ticks
```

The order is exactly the one of `run_tick` and `decide_step`. Nothing comes from outside during a run: the situation is set before tick 0. Only the calls inside one LLM batch run concurrently; the rest is sequential and deterministic.
What happens in a tick (an arrival, an important memory) triggers decisions at the next tick, so nothing cascades.
Every memory write also emits `memory_added` or `memory_refreshed`. Decision contexts are all built before any action is applied.

Sources: `sim/engine.py`, `sim/deciding.py`, `sim/conversation.py`, `sim/triggers.py`, `sim/activities.py`, `agents/contexts.py`, `agents/controller.py`, `llm/caller.py`
