# LLM Final Project: Living Village. Work plan

Legend: [x] done, [~] partly done, [ ] to do.

## Research question and pitch

> **What is the smallest fine-tuned model that can make a village feel alive, and does it fit on a gamer's PC?**

A 9B model in Q4 is about 6 GB, so it fits on an 8–12 GB gaming GPU, without any datacenter hardware. We measure the VRAM each quantized model uses on the server, and that is enough to show whether it fits a consumer card.

**Why fine-tune instead of prompting a big model?** Throughput and cost at scale. A simulated village means thousands of LLM calls, multiplied by every player who has one. A small fine-tuned model served with vLLM handles many more calls per second, for a fraction of the cost, as long as its quality is comparable. Our curves measure exactly that.

## How the project works now

1. **Set the situation.** An event file defines everything before the first tick: the eight characters, who likes whom, what everybody knows, and what only some people know.
2. **Let the village live.** Nothing comes from outside during a run. NPCs decide, talk, whisper, remember, and reflect every night.
3. **Look at what comes out.** The logs and their metrics tell what happened. Then we **interview the NPCs**: we ask them questions and see how they answer, given the story they lived through.

## Decisions

### Changed since the first plan

| First plan | Now | Why |
|---|---|---|
| God mode: interventions at given ticks | **No god.** A starting situation and starting facts, then no outside event | simpler, and the story comes from the NPCs |
| Output: the demo and automatic metrics | Logs and metrics, **plus interviews of the NPCs** | it shows whether an NPC's story really changed it |
| 2 tasks: `decide`, `speak` | 5 tasks: `decide`, `speak`, `reflect`, `summarize`, `narrate`, plus `interview` outside of the simulation | opinions, intentions and plans need a nightly reflection; summaries keep memories short; a narrator says what a thing shows, or stories stall on objects nobody dares to describe (distilled too, unless the students narrate badly at evaluation) |
| Every NPC decides at every tick | Activities last several ticks; an NPC decides only when triggered | far fewer calls |
| `go_to`, `talk_to`, `work`, `give_item`, `rest` | `continue`, `go_to`, `talk_to`, `do_task` (free text) | social-only village: no objects, no money |
| 5–6 NPCs with hand-made tensions | 8 NPCs in fixed roles, generated for each event; a model writes their backstories | many different villages for the dataset |
| Scenario + village + pool of characters | **One YAML file per event**: a village and the lore that starts the story | one file to read, to complete and to run |
| Rumors: a record of who knows which fact, in which version | **Memories only**: a line cites the memories it passes on, and carries their seeds | a starting situation, not rumors, is what we give; the spread is still traced |
| Any graph of 5–6 places | A star of 7 places around the tavern | people keep meeting |
| Gatherings, confrontations as actions | Detected in the log afterwards | nobody declares them, so they are really emergent |
| Reload snapshots to resume | Replay the logs from tick 0 | no state to save and restore |

### Still true

- The simulation runs without UI on the server and is replayed locally from its logs.
- Conversations are capped at 6 lines (`max_turns`), and end earlier once they have done their job.
- Data comes from distillation: the logs of a large teacher model.
- We compare several sizes up to 9B, base and fine-tuned, with the teacher as the reference.
- No player in scope. The `Controller` interface keeps the door open.

## The starting situation

An event file (`config/events/`) holds the lore it was built from (`config/lores.yaml`):

- `situation`: what everybody knows. It is in every prompt.
- `facts`: each one has a `text` and `known_by`, a list of people. They start with it as a memory and may pass it on, aloud or in a whisper.

Dates in these texts are absolute ("the evening of day 3"), because they are still read days later.

Each fact is a seed (`seed_1`, ...). Intentions, actions and gatherings are **seeded** (a fact is a traced cause), **exposed** (a fact was only visible in the prompt) or **emergent** (neither). Events of the `quiet` lore have no situation and no facts: they are the baseline.

## State of the code

The engine is complete and tested with a mock model. Pilot runs of 1 to 2 days used the teacher through OpenRouter (DeepSeek V4.1 Flash 1017, [openrouter.md](openrouter.md)); they led to the behaviour changes below and are compared with `scripts/behaviour_report.py`. How it works: [architecture.md](architecture.md). Diagrams: [engine_overview.html](engine_overview.html).

| Part | State |
|---|---|
| World, clock, tick loop, actions, conversations, whispers, overhearing | done |
| Walking anywhere, doing things together (requests, invitations, agreements in a talk), work that leaves traces | done, to measure on the teacher |
| Memory: importance, deduplication, retrieval by keywords or embeddings | done |
| Nightly reflection: opinions, intentions, plan of the next day | done |
| Starting situation and facts (replaces the god) | done |
| Traces of facts and their spread | done |
| LLM clients (mock, OpenAI-compatible, OpenRouter), retries, fallbacks, budget, resuming | done |
| Logs, snapshots, metrics, comparison of runs | done |
| Re-rendering of the logs as a `short` style dataset | done |
| Event generation: characters, personality, relationships, lore | done; backstories are written by a model ([backstories.md](backstories.md)) |
| Serving the teacher (Qwen3.6-35B-A3B FP8, vLLM, thinking off) and its pre-flight check | scripts ready, never run on the server |
| Interviews of the NPCs: questions, answers, report | done |
| Judging the answers | to do |
| Dataset building (filters, split, stats) and LoRA training script | done, to run on the server |
| Replay viewer (Pygame, reads the logs only) | done |
| Evaluation | to do |

## Task list

### 1. Scoping
- [x] Character cards with tensions, traits, secrets and sociability.
- [x] Location graph, action catalogue and preconditions.
- [x] JSON schemas of `decide`, `speak` and `reflect`, memory format, event log format, event file format.
- [x] Lores: `rumor` (flagship), `party`, `conflict`, `quiet`, `smoke`, Esteban's six (`dragon`, `election`, `spy`, `treasure`, `potion`, `festival`), and `missing_coin` held out for testing.
- [x] Contract of the interviews: questions, context, output format.

### 2. Simulation engine
- [x] World state, tick loop, one tick at a time, deterministic for a given seed.
- [x] Triggered `decide` calls; actions checked twice (`illegal` or `conflict`).
- [x] Conversations, whispers, overhearing.
- [x] Memory and retrieval, relationships that evolve, plans.
- [x] Event log, call log, snapshots, resume.
- [x] God interventions removed, replaced by the starting situation.
- [x] Behaviour after the first pilots: tasks paused by a talk, facts about the day in the prompt, a usual day per character, one memory per conversation, a second decision after a lost race, neglected duties, walks anywhere in one tick, joint walks and tasks with consent, actions agreed in a talk (`come_along`), conversations remembered as a short summary, bystanders keeping at most two lines.
- [x] 7-day rumor pilot (0.40 $): the story stalled from day 3 (the same public scene planned every night), work fell to 11% of the hours, 40% of the hours were walks, and 413 of 415 interruptions came from overhearing one's own name.
- [x] Fixes: one's own name overheard no longer interrupts, `talk_to` "everyone" (a line said aloud to the whole room, interrupting nobody), absent people shown where they were last seen, topics cut at 10 words, the reflection drops intentions that are done, seeds kept only where the words still speak of the fact.
- [x] Run the same pilot again and compare (`behaviour_report.py`, `analyse_run.py`).
- [x] Walks straight to a person, public lines said in turns, invitations that say their cost, six-line conversations. 5-day pilot (0.25 $): plans kept (3 slots dropped instead of 115), 17% fewer walk hours, the first refusals (27), but 44 illegal walks (invitations answered with the asker as target, fixed) and a story stalled on a ledger nobody dared to read out.
- [x] A narrator for close looks (`do_task` with `examine`): what a thing shows is decided once, from the true facts, and told to all present.
- [ ] 3-day pilot: does the story move past its first object? Then fix the number of days.

### 3. Event generation
- [x] Merge of Esteban's random villagers and lores, and of the relationship rules of `npc-generation`.
- [x] One YAML file per event: a lore, eight generated characters, their relationships; TODOs for the writer.
- [x] Instructions and prompt for the model that writes backstories, goals, secrets and strong notes; `--check`.
- [x] Diversity: lores balanced over seeds, names and traits widened (all of Esteban's), `event_diversity.py`, ideas to avoid in the writer's prompt.
- [x] Twins: the same people in another lore, and `compare_interviews.py` to compare their answers.
- [ ] Generate the events of the dataset and have their TODOs written. Review a few by hand.
- [ ] Test events (`--split test`, held-out lores).

### 4. Interviews

Decided: we interview at the start and at the end; the model that played the village answers; the answers are for evaluation only, never for training.

- [x] First questions (`config/interviews/default.yaml`).
- [x] An `interview` task: the NPC answers in character, from its card, the situation, its opinions, intentions and plan, and the memories relevant to the question.
- [x] `python -m village.interview`: from the snapshots, without changing the run.
- [x] Answers side by side, cited memories, origin of each answer, change between start and end.
- [ ] Review the questions together after the first run with a real model.
- [ ] Measure how much an answer changes by chance alone (same state, other sampling seed), to compare with `change`.
- [ ] Score them: faithful to its memories, consistent with its card, does not know what it cannot know, agrees with what happened in the log.

### 5. Serving and server runs
- [x] OpenAI-compatible client with constrained JSON, batched calls, a model per task.
- [ ] First run with a real model (`--pilot`): look at prompts, lengths (512 and 1200 token limits) and cost.
- [x] Prompts ordered for prefix caching; cached tokens, thinking and exact model logged per call.
- [x] `scripts/serve_teacher.sh` and `scripts/check_model.py` (thinking off, short answers, usage reported).
- [ ] Serve the models with vLLM: teacher, base models, fine-tuned models.
- [ ] A script that launches many runs (event × seed × model).

### 6. Replay viewer
- [x] Map, animated NPCs, poses, a dialogue box for conversations and whispers, play, pause, Skip and a timeline to jump. It only reads the logs.
- [x] Inspection panel: profile, opinions, memories, and the day's actions with their thoughts.
- [ ] Intentions and the interview answers in the panel.

### 7. Data (distillation)
- [ ] Teacher runs on many events.
- [x] Extract and re-render `decide`, `speak`, `reflect`, `summarize` and `narrate` calls; invalid calls skipped; test villages refused; `--tasks` leaves a task out.
- [x] `scripts/build_dataset.py`: student style, filters (invalid, illegal actions, empty answers, repeated lines, duplicates, too long), split train/val by event, stats per task.
- [ ] Filters still to do: loops, out of character. Manual review of a sample.
- [ ] Hard cases: absurd facts, facts that contradict what the NPC knows.
- [x] Split into train and validation by event (test events are held out at generation).
- **Done when**: a few thousand clean examples, split between the tasks.

### 8. Training (server)
- [x] LoRA script `scripts/train_student.py` (transformers + peft, the student's chat template, prompt masked in the loss, too long examples dropped, loss curves saved), tested on SmolLM2-135M on CPU.
- [ ] Check on the server, for each student, that its template renders our prompts as expected (Qwen3 adds an empty think block to answers).
- [ ] One batched session: all sizes up to 9B, with loss curves saved.
- [ ] One round of data fixes after the first evaluation, then retrain.
- [ ] Bonus only: DPO on typical failures.

### 9. Evaluation
- [x] Automatic metrics of a run: valid outputs, illegal actions, task diversity, spread of each fact, intentions, plans, affinity, gatherings, divergence between runs.
- [ ] Run the test events with every model, with the same seeds.
- [ ] Distortion of each fact along its spread, compared with the original text.
- [ ] **Interviews** with every model, scored by an LLM judge, **checked against about 50 hand-scored answers**.
- [ ] Performance: calls/s and tokens/s, VRAM of each model in Q4, latency on our local PC.
- [ ] Plots: quality vs model size, base vs fine-tuned, quality vs throughput.
- [ ] Error analysis with 3–4 commented excerpts.

### 10. Deliverables
- [x] README, commented code, architecture document.
- [x] Diagrams and overview page for the presentation (examples to redo with a real model).
- [ ] Bookmarked demo replays and interviews, plus a backup video.
- [ ] Report: problem, design, implementation, evaluation, limitations, future work.
- [ ] Slides and timed rehearsals (7 minutes).
- [ ] Task allocation table, filled in as we go.
- [ ] Models and heavy logs on an external link (submission is limited to 200 MB).

## Open questions

- Who scores the answers: a judge model, us, or both? Which judge?
- Should an NPC be free to lie in an interview? Today it is told that nobody will hear its answer.
