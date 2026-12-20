// Build from the repository root: typst compile --root . deliverables/report.typ
#import "team.typ": team-table
#set document(title: "Living Village: small fine-tuned language models for game characters")
#set page(paper: "a4", margin: (x: 2.2cm, y: 2.2cm), numbering: "1")
#set text(font: ("Arial", "Liberation Sans"), size: 10pt, lang: "en")
#set par(justify: false, leading: 0.68em, spacing: 1em)
#set heading(numbering: "1.1")
#show heading.where(level: 1): it => block(above: 1.7em, below: 0.8em, text(size: 15pt, it))
#show heading.where(level: 2): it => block(above: 1.3em, below: 0.6em, text(size: 11.5pt, it))
#set table(stroke: (x, y) => (bottom: 0.5pt + luma(190)), inset: 5.5pt, align: left)
#show table: set text(size: 9pt)
#show figure.caption: set text(size: 9pt, fill: luma(70))
#show link: set text(fill: rgb("#1D4ED8"))
#let base-color = rgb("#9AA5B1")
#let tuned-color = rgb("#2F6B4F")
#let teacher-color = rgb("#C98A1B")

#text(size: 22pt, weight: "bold")[Living Village]
#v(-0.5em)
#text(size: 12.5pt)[Small fine-tuned language models for game characters that live on the player's PC]
#v(0.2em)
Final project report · December 2026 · Code: #link("https://github.com/GabrielPlayeur/village_sim")

#block(fill: luma(244), inset: 11pt, radius: 4pt, width: 100%)[
  *Summary.* Game studios want characters that remember, talk and act on their own, but a large
  model in the cloud is billed for every call of every player. We ask what is the smallest
  fine-tuned model that keeps a village alive, and whether it fits on a gamer's PC. We built a
  village of eight characters driven by a language model, had a 35B teacher play 30 stories, and
  trained four Qwen3.5 students (0.8B to 9B) on its decisions with LoRA. On a test story kept out of training,
  fine-tuning cut the hours lost to impossible actions from 65% to 3% for the 4B model, as low
  as the teacher. Five unusual stories confirm it (62% to 4%). *Our answer is the 4B*: the smallest fine-tuned student whose interview scores stay within 0.15
  points of the teacher. In 4-bit it needs about 3.5 GiB of GPU memory by our calculation.
]

= The industry problem

Most characters in games repeat written lines. Studios are now trying language models to make them
react to what happens. NVIDIA and KRAFTON have shipped small on-device models in _PUBG_ and
_inZOI_ @ally @inzoi, which shows both the demand and the constraint: the model has to run next to
the game.

A whole village is harder than one companion. Characters must decide, talk and remember all day,
including when the player is not looking. _Generative Agents_ @park showed that 25 such characters
produce believable social behaviour, at a cost of thousands of dollars in API credits for two
simulated days. That does not work for a game sold once and played for a hundred hours.

#table(
  columns: (3.8cm, 1fr),
  table.header([*Need of a studio*], [*What it means for the model*]),
  [No cost per player], [Run locally, on the GPU the player already owns],
  [Room for the game], [Use a fraction of the memory of an 8 GB card],
  [Actions the game can run], [Always valid JSON, with existing places and people],
  [Characters that hold together], [Answers that fit their memories, goals and relationships],
)

In our logs, the fine-tuned 4B reads about 384,000 tokens and writes 28,000 per simulated day for
eight characters. A cloud bill grows with that number, for each player and each day played.

*Who would use it.* Studios making life simulations, role-playing or management games. The engine
is headless and logs everything, so it can also serve to test a story before writing it into a game.

= System design

#figure(image("/docs/diagrams/export/00_big_picture.png", width: 100%), caption: [From an event file to the replay, the interviews and the training data.])

An *event file* describes eight villagers (personality, goals, secrets, relationships) and a
starting situation. From there nobody intervenes. Each simulated hour, or tick, the engine:

+ works out which villagers are free or interrupted, and shows each one only what they can perceive;
+ asks the model for a decision (`go_to`, `talk_to`, `do_task`, `continue`) as JSON;
+ checks it against the rules of the world, then settles conflicts between villagers;
+ plays the conversations line by line, including whispers and people who overhear;
+ writes what each villager saw or heard into their own memory.

At night each villager reflects: opinions change, intentions form, and the next day is planned.

*The model proposes, the engine disposes.* The model never changes the world directly. A decision
that names an unknown person or place is refused, and the villager loses an hour resting. This keeps
the simulation sound with any model, and gives us a measure: the share of hours lost that way.

*Memory.* Each villager has a private list of memories with an importance score. A prompt receives
the most relevant ones, scored by recency, importance and shared words. Prompts therefore stay
near 1,600 tokens for a decision, whatever the length of the game.

*Traceable.* Every call is logged with its context, prompt and answer. The same logs feed the
graphic replay, the evaluation and the training set. An interrupted run resumes without paying
again for a call.

= Technical implementation

== Distillation: from the teacher's runs to a dataset

The teacher is Qwen3.6-35B-A3B in FP8, served by vLLM on one NVIDIA L20 (46 GB). It played ten
stories with three seeds each. `build_dataset.py` turns these 30 runs into training examples:

- *Filtering.* 2,386 answers that led to an impossible action were dropped, 46 repeated lines,
  5 invalid answers and 1 that was too long. The student learns only from what worked.
- *Shorter prompts.* The teacher played with detailed prompts. The same calls are written again in a
  short style, so that the student needs fewer tokens at play time.
- *Split by story.* 34,409 training examples come from nine stories; 4,549 validation examples from
  a tenth. The test stories were never played for training.

== LoRA fine-tuning

#table(
  columns: (4.2cm, 1fr),
  table.header([*Setting*], [*Value*]),
  [Students], [Qwen3.5 0.8B, 2B, 4B and 9B, same data for all],
  [Examples], [a random sample of 6,000, two epochs, 750 optimizer steps],
  [LoRA], [rank 16, alpha 32, on attention and feed-forward projections],
  [Loss], [on the answer only: the prompt is masked],
  [Optimization], [learning rate 2e-4 with warm-up and cosine decay, 16 accumulated examples per step],
)

Final validation loss falls with size: 0.661 (0.8B), 0.559 (2B), 0.460 (4B), 0.412 (9B). For the
three largest it was slightly lower after the first epoch, so one epoch may be enough.

== Challenges and decisions

#table(
  columns: (4.4cm, 1fr),
  table.header([*Problem met*], [*What we did*]),
  [GPU out of memory during training, even at 0.8B], [Qwen3.5 has a vocabulary of 248,000 tokens, so the output scores of one long example take about 4 GB. We train one example at a time and accumulate 16.],
  [The chat template opened a thinking block], [Thinking is disabled in the same way for training and for play, otherwise prompts do not match.],
  [Stories that stalled], [Pilots showed villagers planning the same scene every night. We added interruptions, shared activities with consent, and a narrator that says what an object shows.],
  [Invalid output], [Answers are constrained by a JSON schema, checked again, and retried with the reason for the refusal.],
  [A server without access to GitHub or Hugging Face], [Code pushed over SSH, models from a mirror, and one script that resumes the whole pipeline where it stopped.],
)

= Evaluation

== Data

Nine configurations are compared: four students, each before (_base_) and after fine-tuning, and
the teacher. Each one plays its own villages of five days, with the same events and seeds.

#table(
  columns: (3.4cm, 2cm, 1fr),
  table.header([*Test set*], [*Runs*], [*Content*]),
  [Missing coin], [36], [A theft at the tavern. Two villages, two seeds. Theme held out of training.],
  [Edge cases], [45], [Five unusual situations: a binding promise, a forbidden love, real magic, an oracle who is always wrong, a phone found on the road. One seed.],
)

== Metrics

- *Behaviour* (81 runs). _Hours lost_: waking hours spent on the rest imposed after an impossible
  decision. We also count conversations and plans followed. No model judges this: it is counted in the logs.
- *Interviews* (36 runs). Villagers answer the same questions before and after the story. DeepSeek
  scores 2,520 pairs of answers from 1 to 5, without knowing which model wrote them.
- *Hardware.* GPU memory needed by each student in 4-bit (Q4_K_M).

== Result 1: fine-tuning makes the village move

#let rows = csv("/evaluation/results/behaviour.csv", row-type: dictionary)
#let value(events, model, key) = float(rows.find(r => r.events == events and r.model == model).at(key))
#let bar(v, color) = box(width: 100%, height: 11pt, {
  place(left + horizon, rect(width: v * 88%, height: 9pt, fill: color, radius: 1pt))
  place(left + horizon, dx: v * 88% + 3pt, text(size: 8pt)[#calc.round(v * 100)%])
})
#figure(
  {
    show table: set text(size: 8.5pt)
    table(
      columns: (2.6cm, 1fr, 1fr),
      stroke: none, inset: (x: 5pt, y: 2pt), align: left + horizon,
      table.header([], [*Missing coin*], [*Edge cases*]),
      ..("0.8B", "2B", "4B", "9B").map(s => (
        [#s base], bar(value("missing_coin", "Qwen3.5-" + s + "-base", "imposed_rest_share"), base-color), bar(value("edge", "Qwen3.5-" + s + "-base", "imposed_rest_share"), base-color),
        [#s *fine-tuned*], bar(value("missing_coin", "Qwen3.5-" + s + "-v1", "imposed_rest_share"), tuned-color), bar(value("edge", "Qwen3.5-" + s + "-v1", "imposed_rest_share"), tuned-color),
      )).flatten(),
      [Teacher 35B], bar(value("missing_coin", "Teacher", "imposed_rest_share"), teacher-color), bar(value("edge", "Teacher", "imposed_rest_share"), teacher-color),
    )
  },
  kind: image,
  caption: [Waking hours lost to impossible decisions. Lower is better.],
)

#let c(m) = str(value("missing_coin", m, "conversations_per_run"))
Before training, villagers lose 40% to 83% of their day on the missing coin story. After training, 3% to 8%, against 5% for
the teacher. The edge cases show the same gap. The 4B base model held a single
conversation in four runs (#c("Qwen3.5-4B-base") per run); once fine-tuned, #c("Qwen3.5-4B-v1") per run, close to the teacher's #c("Teacher").

The cause is precise. For the 4B base model, nine refused decisions in ten name an unknown target: it writes a
person's name, or puts a place in the field for a person, where the prompt asks for an identifier. Fine-tuning taught the interface of the game. A more tolerant parser would
help the base models, and we have not measured by how much.

== Result 2: the 4B answers like the teacher

#figure(
  table(
    columns: (3.2cm, 1fr, 1fr, 1fr, 1fr),
    align: (left, right, right, right, right),
    table.header([*Model*], [*Faithful to memories*], [*In character*], [*Plausible*], [*Coherent over time*]),
    [0.8B fine-tuned], [3.10], [4.03], [3.62], [3.04],
    [2B fine-tuned], [3.35], [4.31], [3.86], [3.38],
    [4B base], [4.11], [4.52], [4.12], [3.85],
    [*4B fine-tuned*], [*3.97*], [*4.62*], [*4.25*], [*4.10*],
    [9B fine-tuned], [3.87], [4.61], [4.22], [3.84],
    [Teacher 35B], [3.87], [4.76], [4.22], [4.02],
  ),
  caption: [Mean interview scores from 1 to 5. All nine configurations are in `evaluation/results/overview.md`.],
)

The fine-tuned 4B is the smallest fine-tuned student within 0.15 points of the teacher on all four
scores. The 2B is 0.36 to 0.63 points behind. Training improved the 4B's coherence over time
(+0.245) but lowered its faithfulness (-0.140): it tells more, and sometimes states more than its
memories support.

The 4B base model also scores well here, although its village hardly moves. It is
easier to stay faithful when almost nothing happens. This is why we read both results together.

== Result 3: does it fit on a gamer's PC?

#let vram = csv("/evaluation/results/vram_estimate.csv", row-type: dictionary)
#figure(
  table(
    columns: (1fr, 1fr, 1fr, 1.3fr, 1.6fr),
    align: (left, right, right, right, left),
    table.header([*Student*], [*Weights*], [*Cache*], [*Total*], [*Smallest usual card*]),
    ..vram.zip(("4 GB", "4 GB", "6 GB (4 GB with no game)", "8 GB, little room left")).map(((r, card)) => (
      r.model.replace("Qwen3.5-", ""), [#calc.round(float(r.weights_gib), digits: 1) GiB], [#calc.round(float(r.cache_gib), digits: 1) GiB], [#r.total_low_gib to #r.total_high_gib GiB], card,
    )).flatten(),
  ),
  caption: [GPU memory in Q4_K_M with 8,192 tokens of context. Calculated, not measured.],
)

Memory = weights + cache + overhead. Weights are the size of the 4-bit file; LoRA is merged into
them and adds nothing. The cache stays small because only one layer in four of Qwen3.5 uses full
attention; the others keep a state of fixed size. The overhead of the runtime is an assumption, 0.5 to 0.8 GiB.

On an 8 GB card the 4B leaves more than 4 GB for the game. The 9B fits too, but leaves less than
2 GB. Speed still has to be measured: a village day of the 4B is about 384,000 tokens read
and 28,000 written, part of which a prompt cache avoids.

== Limitations

- *Full precision was judged, 4-bit was not.* The scores come from the models served by vLLM on the
  server. The effect of 4-bit quantization on quality is unknown.
- *Few stories.* The interviews cover two villages of one story. The edge cases widen the behaviour
  measures, with one seed, and were not judged.
- *An imperfect judge.* One person scored 48 cases blind. Agreement with the judge is modest
  (weighted kappa from 0.26 for faithfulness to 0.46 for coherence), so small gaps
  should not be over-read.
- *Different prompts.* The teacher plays with the detailed prompts, the students with the short ones.
- *Visible flaws.* A fine-tuned villager sometimes repeats the line it has just heard.
- *No player yet.* Nobody can talk to the villagers during a run, and we did not test with players.

= The demo

The demo is the graphic replay of a real run. In a village played by the fine-tuned 4B, the coin box is
found empty. Only Mabel knows that Sigrid was seen counting silver before dawn. On day 1 she tells
Fergus; on day 2 Fergus confronts Sigrid. Nobody wrote that scene.

#figure(image("demo_screenshot.png", width: 41%), caption: [Day 2 in the replay: the rumour has reached Sigrid.])

```
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,viz]"
python scripts/runs_archive.py unpack               # the 81 evaluation runs
python src/village/visual_replay/loop.py            # pick a run, H for help
python -m village.run --event config/events/smoke.yaml --backend mock   # a run without a model
```

No GPU or API key is needed for these commands. `README.md` explains how to play a new story with a
real model, and `docs/engine_overview.html` documents the whole engine.

= Team

#team-table

AI coding agents helped write the code and the documentation, as the course allows.

= Conclusion

A 4B model, fine-tuned on the decisions of a larger one, runs our village as reliably as that 35B
teacher and answers interviews almost as well. Its calculated footprint leaves room for a game on a
common card. The next steps are to measure the quality and the speed of the 4-bit version on a
gaming card, then to let a player join the village.

#bibliography("references.yml", title: "References", style: "ieee")
