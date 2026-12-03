# Who hears what: normal line or whisper

```mermaid
flowchart LR
    line["SpeakOutput<br/>utterance, whisper, because_memory_ids"]:::llm
    seeds["seeds of the line: cited memories<br/>+ reason of the conversation,<br/>if its words still speak of the fact"]:::code
    ut["utterance event<br/>overheard_by or noticed_by"]:::data
    endc["end of the conversation:<br/>remember_conversation"]:::code
    sum["summarize call:<br/>2-3 sentences, cut beyond 60 words"]:::llm
    p["each participant: one memory,<br/>the summary (or the words if short)"]:::state
    q{"bystander: a loud line<br/>new to them or naming them?"}:::code
    o["one memory: at most 2 of those lines<br/>overheard 6, own name 6"]:::state
    none["nothing"]:::state
    w["a whisper: observation<br/>'X whispered something to Y', no content"]:::state
    news{"brought a fact new<br/>to the participant?"}:::code
    imp["heard 8, whispered 9<br/>(else heard 5)"]:::state
    line --> seeds --> ut
    seeds --> endc
    endc --> sum --> p --> news
    news -- yes --> imp
    endc --> q
    q -- yes --> o
    q -- no --> none
    endc --> w
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

There are no rumors as such: what someone hears is a memory, with the seeds of the lines it holds.
Memories are written once per conversation, not per line, and participants keep a summary: talk would otherwise fill everybody's memory, and so their prompts. Seeds and importance come from the lines, not from the summary.
Speakers can only cite memories that their prompt showed them; another id is dropped and counted.
A noticed whisper carries the seeds but not the words: the bystander learns that there is a secret, not the secret.
Overhearing one's name counts 6, below the interruption threshold (7): at 8, one talk at the tavern set off the next, and the village stopped working.
A line said to `everyone` is not overheard: all present hear it as said to them (heard 5, or 6 if it brings them a fact): never an interruption, so the room does not all turn to the speaker at once.

Sources: `sim/speech.py`, `models/memory.py`
