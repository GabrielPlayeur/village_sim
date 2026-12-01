# Who hears what: normal line or whisper

```mermaid
flowchart LR
    line["SpeakOutput<br/>utterance, whisper, mentions_rumor"]:::llm
    q{"whisper?"}:::code
    n1["listener: heard<br/>full text"]:::state
    n2["bystanders: overheard<br/>full text"]:::state
    w1["listener: whispered<br/>full text"]:::state
    w2["bystanders: observation<br/>no content"]:::state
    r1{"mentions a rumor<br/>that is new to them?"}:::code
    learn["RumorBook.learn<br/>via told, whispered or overheard"]:::state
    ev["rumor_learned event"]:::data
    ut["utterance event<br/>overheard_by or noticed_by"]:::data
    line --> ut
    line --> q
    q -- no --> n1 & n2
    q -- yes --> w1 & w2
    n1 & n2 & w1 --> r1
    r1 -- yes --> learn --> ev
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

Speakers can only pass on rumors that their prompt showed them; another id is dropped and counted.
Each NPC keeps the first version it heard and from whom, so the spread of a rumor is a tree. It retells its own version.
A noticed whisper carries the seeds but not the rumor: the bystander learns that there is a secret, not the secret.

Sources: `sim/speech.py`, `agents/rumors.py`, `models/memory.py`
