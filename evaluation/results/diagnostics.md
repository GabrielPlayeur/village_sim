# What the interview logs tell us

## How much can wording change with the same opening prompt?

Across 1,249 matched conditions, the mean keyword distance was **0.773**
between the two opening answers and **0.892** between opening and final
answers. Even with identical opening messages, two samples can use substantially
different words. Lexical distance alone cannot establish whether a villager
responded coherently to an experience.

We used the engine's keyword extraction and Jaccard distance. The distance
is one minus the intersection size divided by the union size, with zero for
two empty sets. It measures word overlap, so paraphrases can score far apart.

We matched the model, instance, NPC, question and opening messages across
seeds 1 and 2. Of 1,260 opening pairs, 1,254 had no retries at the start.
Requiring both corresponding end interviews to be valid and free of retries
left 1,249 conditions. For each condition we compared the two opening answers
and averaged the two within-seed start–end distances. Each condition contributes
once to each mean. The [model breakdown](sampling.csv) pools conditions for
the ALL row. The difference between the two means is descriptive.

These checks do not enter the four judge scores.

## Did the NPC cite a memory ID it could see?

We matched every entry in the raw `because_memory_ids` list against the IDs
visible to that villager in that interview, before the engine discarded
unknown IDs. The table counts each answer at most once in each column.

| Phase | Answers | Visible memories | Any retained ID | Any unknown ID | Both kinds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Opening | 2,520 | 324 | 277 | 1,425 (56.55%) | 10 |
| Final | 2,520 | 2,469 | 2,293 | 147 (5.83%) | 61 |

Of the 1,425 opening answers with an unknown ID, 1,414 had no visible memories.
The available evidence changes substantially between phases. The lower final
rate alone cannot show that citation skill improved over time.

### Final answers containing at least one unknown ID

| Qwen3.5 size | Base | V1 |
| --- | ---: | ---: |
| 0.8B | 20/280 (7.14%) | 4/280 (1.43%) |
| 2B | 42/280 (15.00%) | 7/280 (2.50%) |
| 4B | 2/280 (0.71%) | 27/280 (9.64%) |
| 9B | 11/280 (3.93%) | 14/280 (5.00%) |

The teacher had 20/280 (7.14%). V1 had fewer such answers at 0.8B and 2B,
and more at 4B and 9B. Models can also choose to omit citations. The 4B
Base and V1 models cited at least one ID in 234 and 257 final answers,
respectively. All 27 affected 4B V1 answers had visible memories.

The [full table](citations.csv) also reports ID occurrences. Repetitions
count separately there. Of 8,907 final ID occurrences, 293 (3.29%) were
unknown. An empty list adds zero occurrences. The ID rate is blank when
no IDs were cited. A valid ID establishes availability only. The cited
text may still fail to support the claim. The judge received the visible
memory text without the NPC's own citation list.
