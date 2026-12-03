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
    E->>M: finish_due_activities: "I finished ...", a task paused for a talk resumes
    E->>D: tick_started
    Note over E: at night, run_night_tick replaces all the rest
    E->>M: notice_neglected_duties (after a morning or an afternoon)
    E->>T: who must decide, and why? (not those who agreed in a talk)
    T-->>E: triggers per NPC
    E->>M: carry out the actions agreed in last tick's talks, no call
    E->>R: one DecideContext per triggered NPC
    R->>M: retrieve top_k memories
    R->>P: context
    P->>L: one batch of messages
    L->>V: parse_output (one retry, then fallback)
    L->>D: CallRecord
    V-->>E: check against the state each NPC saw
    Note over E: shuffle (seeded), requests to do something together first
    E->>L: invited companions answer, in the same round
    E->>V: check again (conflict?)
    E->>D: action event with its outcome
    E->>M: _apply: walk (the whole way, in the tick), task or talk, alone or together
    Note over E: talk_to "everyone": one line said aloud to all here, no conversation
    Note over E: a free NPC who lost a race decides once more (second round)
    E->>L: narrate each thing examined this tick (do_task with examine), unless already found
    E->>M: the examiner and everyone there remember the finding, true for good
    E->>L: lines said to everyone, in turns per place: each speaker hears those before, all present remember them
    loop up to max_turns = 6, all conversations together
        E->>R: speak_context (with a proposal to answer, if any)
        R->>P: context
        P->>L: one batch of lines
        L->>D: CallRecord
        E->>D: utterance
    end
    E->>L: summarize each conversation of 3 lines or more, one batch
    E->>M: remember_conversation: a summary per participant, bystanders only news
    E->>M: count the day: hours per task kind, work per period
    E->>M: see_each_other: who was with whom, shown later as "last seen"
    E->>D: snapshot every snapshot_every = 6 ticks
```

The order is exactly the one of `run_tick` and `decide_step`. Nothing comes from outside during a run: the situation is set before tick 0. Only the calls inside one LLM batch run concurrently; the rest is sequential and deterministic.
What happens in a tick (an arrival, an important memory) triggers decisions at the next tick, so nothing cascades. Within a tick, at most two rounds of decisions: a lost race gets a second call.
Every memory write also emits `memory_added` or `memory_refreshed`. Decision contexts of a round are all built before any action of that round is applied.

Sources: `sim/engine.py`, `sim/deciding.py`, `sim/conversation.py`, `sim/speech.py`, `sim/triggers.py`, `sim/activities.py`, `sim/walking.py`, `sim/duties.py`, `agents/contexts.py`, `agents/controller.py`, `llm/caller.py`
