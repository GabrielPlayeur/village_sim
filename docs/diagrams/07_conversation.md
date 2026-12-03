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
        participant S as speech.py
    end
    box rgb(251,207,232) LLM
        participant L as speak call
    end
    box rgb(220,252,231) Logs
        participant D as EventLog
    end
    A->>C: talk_to(target, topic), legal and not busy
    C->>D: conversation_started (topic, seeds)
    loop until end_conversation or an agreement, at most max_turns = 6
        Note over A,O: the initiator speaks first, then they alternate
        C->>L: SpeakContext (transcript, turns_left, topic on line 1, proposal to answer)
        L-->>C: utterance, emotion, whisper, because_memory_ids, end_conversation, propose, come_along
        C->>S: spread_words
        S->>D: utterance (overheard_by or noticed_by, propose, come_along)
        opt come_along: the other one's proposal accepted
            C->>A: agreement: the next tick is chosen for both
        end
    end
    C->>L: summarize call (3 lines or more), all conversations in one batch
    L-->>C: summary, 2-3 sentences (cut beyond 60 words)
    C->>S: remember_conversation
    S->>A: one memory: "I went to talk with B about ... <summary>"
    S->>B: one memory: "A came to talk with me. <summary>"
    S->>O: at most 2 lines new to them or naming them, and noticed whispers
    C->>D: conversation_ended (why, summary, summary_call_id)
```

A line may `propose` something to do together right after (a walk, or a task); the other one's next line answers with `come_along` (true only to go or do it together). Accepted, the conversation ends and, at the next tick, the engine carries it out without asking either of them. Refused, the conversation goes on.
All conversations of a tick advance together, so one turn of all of them is a single LLM batch; so are their summaries. A conversation of one or two lines, or whose summary failed, is remembered word for word.
Nobody else joins: bystanders only listen, and may react at the next tick.
To speak to a whole room, `talk_to` takes the target `everyone` (at least two people here): one speak call, one line, no answer in that hour. Several speakers at one place take turns, each seeing the lines said before. Everyone still here remembers it in full, as heard ("Mara said to everyone at the tavern: ..."), at most importance 6: nobody is interrupted, each reacts at its next decision. A confession or an accusation can then be made before all.
Topics are cut at 10 words: they are repeated in memories, day lines and summaries.

Sources: `sim/conversation.py`, `sim/speech.py`, `sim/deciding.py`, `models/contexts.py`, `models/llm_io.py`, `models/activity.py`
