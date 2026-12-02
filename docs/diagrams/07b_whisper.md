# Who hears what: normal line or whisper

```mermaid
flowchart LR
    line["SpeakOutput<br/>utterance, whisper, because_memory_ids"]:::llm
    seeds["seeds of the line: cited memories<br/>+ reason of the conversation"]:::code
    q{"whisper?"}:::code
    n1["listener: heard<br/>full text"]:::state
    n2["bystanders: overheard<br/>full text"]:::state
    w1["listener: whispered<br/>full text"]:::state
    w2["bystanders: observation<br/>no content"]:::state
    news{"a fact that is<br/>new to them?"}:::code
    imp["more important:<br/>overheard 6, heard 8, whispered 9"]:::state
    ut["utterance event<br/>overheard_by or noticed_by"]:::data
    line --> seeds --> ut
    seeds --> q
    q -- no --> n1 & n2
    q -- yes --> w1 & w2
    n1 & n2 & w1 --> news
    news -- yes --> imp
    classDef code fill:#DBEAFE,stroke:#2563EB,color:#111827
    classDef llm fill:#FBCFE8,stroke:#BE185D,color:#111827
    classDef data fill:#DCFCE7,stroke:#15803D,color:#111827
    classDef state fill:#FEF3C7,stroke:#B45309,color:#111827
    classDef planned fill:#F3F4F6,stroke:#9CA3AF,color:#6B7280,stroke-dasharray:5 4
```

There are no rumors as such: what someone hears is a memory, with the seeds of the line.
Speakers can only cite memories that their prompt showed them; another id is dropped and counted.
A noticed whisper carries the seeds but not the words: the bystander learns that there is a secret, not the secret.

Sources: `sim/speech.py`, `models/memory.py`
