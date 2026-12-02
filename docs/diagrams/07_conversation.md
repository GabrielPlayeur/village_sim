# A conversation

```mermaid
sequenceDiagram
    box rgb(254,243,199) NPCs
        participant A as Initiator
        participant B as Target
        participant O as Bystanders
    end
    box rgb(219,234,254) Pure code
        participant C as conversation.py<br/>run_conversations
        participant S as speech.py<br/>spread_words
    end
    box rgb(251,207,232) LLM
        participant L as speak call
    end
    box rgb(220,252,231) Logs
        participant D as EventLog
    end
    A->>C: talk_to(target, topic), legal and not busy
    C->>D: conversation_started (topic, seeds)
    loop until end_conversation, at most max_turns = 4
        Note over A,O: the initiator speaks first, then they alternate
        C->>L: SpeakContext (transcript, turns_left, topic on line 1)
        L-->>C: utterance, emotion, whisper, because_memory_ids, end_conversation
        C->>S: the line
        S->>D: utterance (overheard_by or noticed_by)
        alt normal line
            S->>B: "A told me: ..."
            S->>O: "A said to B: ..."
        else whisper
            S->>B: "A whispered to me: ..."
            S->>O: "A whispered something to B."
        end
    end
    C->>D: conversation_ended (ended_by_speaker or turn_limit)
```

A and B alternate as speaker and listener; the memories are drawn for a line by A. The speaker also remembers "I told B: ..." or "I whispered to B: ...".
All conversations of a tick advance together, so one turn of all of them is a single LLM batch.
Nobody else joins: bystanders only listen, and may react at the next tick.

Sources: `sim/conversation.py`, `sim/speech.py`, `models/contexts.py`, `models/llm_io.py`
