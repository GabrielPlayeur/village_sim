# Architecture

The engine has no UI. It reads YAML, runs a tick loop, calls an LLM, and writes logs.
Everything else (viewer, training, evaluation) works from those logs.

## A run is a scenario in a village

- A **scenario** (`config/scenarios/`) says how long to run and what the starting situation is. It points at
  people by **slot** (`guard`, `villager_2`) and writes their names as `{guard}`.
- A **village** (`config/villages/`) says who fills each slot, who lives in which house, and who
  likes whom. `--village` overrides the scenario's default.
- `config.py` puts both together, replaces slots by people and checks every id. From there on the
  engine only sees character ids.

Everything is set before the first tick, and nothing comes from outside afterwards. `situation` is
what everybody knows and is in every prompt. `facts` are known by some people only:
`sim/situation.py` makes each one a memory of theirs, and news that they may pass on. A fact triggers
no decision by itself. Dates in these texts are absolute, because they are read again days later.

The map is a star: the tavern is the center and everything else is one step away from it, so
going from one leaf to another takes two ticks. Roles are in `config/roles.yaml`: people with a
profession sleep at their workplace, villagers in their own house.

`config/splits.yaml` keeps characters and scenarios aside. Training villages cannot contain held-out
characters, and held-out scenarios only run in villages with `split: test`.

Villages are written by hand for now: their generation is developed separately. The contract is
`models/village.py`: anything that writes such a file can feed the engine.

## One tick

```
   config/*.yaml                                             runs/<run>/
        |                                                         ^
        v                                                         |
  +-----------+                                          events.jsonl, calls.jsonl,
  | WorldState|  clock, graph, NPCs, rumors              snapshots/, summary.json
  +-----------+                                                   |
        |                                                         |
        |   1  finish activities whose time is up                 |
        v                                                         |
   is it night? --yes--> first night tick: reflect (LLM batch)    |
        |                then walk home, sleep ------------------>|
        no                                                        |
        |   2  collect triggers: who must decide, and why         |
        |   3  decide (LLM batch), check, execute in random order |
        |   4  conversations: speak (one LLM batch per turn)      |
        +-------------------------------------------------------->|
```

The loop is `run_tick` in `sim/engine.py`. The only concurrency is inside an LLM batch, so
the rest reads like ordinary sequential code and same-seed mock runs are identical.

Consequences of a tick (an arrival, an important memory) trigger decisions at the **next**
tick, so nothing cascades within a tick.

## The day cycle

A day has `ticks_per_day` ticks (24 by default) in four equal periods.

| Period | What happens |
|---|---|
| morning, afternoon, evening | tasks, moves, decisions, conversations |
| night, first tick | every NPC makes one `reflect` call; the affinity matrix is saved |
| rest of the night | NPCs walk to where they sleep, one edge per tick, then sleep; no LLM call |
| dawn | everybody wakes up and decides; the plan written last night applies |

## When does an NPC decide?

Activities last several ticks. A running activity costs no LLM call. `sim/triggers.py` asks
an NPC to decide only for these reasons:

| Trigger | Condition |
|---|---|
| `important_memory` | a memory with importance >= `interrupt_importance` |
| `plan_slot` | a slot of today's plan starts |
| `arrival` | someone relevant arrived, and the cooldown is over |
| `activity_ended` | nothing to do |

An arrival is relevant if |affinity| >= `arrival_min_affinity`, or the person is named in an
active intention or the current plan slot.

A call with several triggers is counted once in the metrics, under the first type of this table.

## What becomes of an action

`world/actions.py` holds the whole catalogue. Each choice is checked twice:

1. against the state the model saw. If it fails, it is `illegal`: the model's fault;
2. again when its turn comes. If it fails now, it is a `conflict`: someone acted first.

| Outcome | Meaning | Effect |
|---|---|---|
| `executed` | valid | the action happens |
| `illegal` | impossible from the start | rest for one tick |
| `fallback` | the model gave no usable output | rest for one tick |
| `conflict` | lost a race | keep the current activity, or rest one tick |
| `interrupted` | drawn into a conversation first | same |

A rest imposed this way is not a choice, so nobody sees it or remembers it.

There are four actions: `continue`, `go_to` (one edge), `talk_to` (with a topic) and `do_task`
(free text of at most 12 words, a kind, 1 to 8 ticks). The engine does not judge whether a task
makes sense: a judge can do it later from the log.

## Tasks are independent but visible

A task runs for its duration and changes no relationship by itself. Everybody present when it
starts, or who arrives while it runs, remembers "<name> is <task> at <place>". The actor
remembers "I finished <task>", or "I left <task> unfinished" if it drops it. Being talked to does
not stop a task.

## Who hears what

| | Normal line | Whisper |
|---|---|---|
| listener | "X told me: ..." | "X whispered to me: ..." |
| everybody else here | "X said to Y: ..." | "X whispered something to Y." (no content) |
| a rumor in it is learned by | listener and bystanders | listener only |

Seeds follow the same paths, and also the noticed whisper: leaving a bystander's memory untagged
would make what it causes look emergent.

## Memory and social life

- **Memories** (`agents/memory.py`) are ranked by recency + importance + relevance
  (`agents/retrieval.py`). Relevance is keyword overlap, or embeddings with
  `--embeddings` (one vector per text, computed when the memory is written). The NPC's own
  actions count half. An identical memory is refreshed (recent again, highest importance, merged
  seeds) instead of repeated, and never interrupts twice.
- **Importance** is a heuristic per kind, in `models/memory.py`. Overhearing a line with one's own
  name in it is important enough to react at once.
- **Opinions** of everybody the NPC is not neutral about, and active **intentions**, are always in
  the prompts. Opinions, intentions and **plans** are changed only by `reflect`
  (`agents/reflection.py`). Invalid ids are dropped and counted.
- **Rumors** (`agents/rumors.py`): each NPC keeps the first version it heard and how (`start`,
  `told`, `whispered`, `overheard`), so the spread is a tree. Speakers retell their own version.

## Provenance: seeded, exposed or emergent

Every starting fact is a seed (`seed_1`, `seed_2`, ...). Intentions and actions are
classified in three buckets (`models/provenance.py`):

- **seeded**: a seed is a traced cause. For an intention, a cited memory or the intention it
  continues. For an action, the intention it serves or what triggered the decision.
- **exposed**: a seed was visible in the prompt but is not a traced cause.
- **emergent**: neither.

Seeds travel through memories: what is said about a tagged rumor (a fact, once told), the initiator's lines in a
seeded conversation, and what people see. Routine actions (`go_to`, `do_task`) pass a seed on only
when they serve a seeded intention.

Limits to state in the report: influence through opinion notes, or through lines where the model
did not tag the rumor, is not traced. Exposure also grows over time. The `baseline`
scenario, without facts, is the clean reference. The situation everybody knows is not traced.

## Interruptions and resuming

`calls.jsonl` and `events.jsonl` are written and flushed as the run goes, a batch of calls at a
time. Resuming does not load a snapshot: it **replays** the run from tick 0.

1. `recording/resume.py` repairs the logs: it drops a line cut by a crash, the `run_stopped` event,
   and trailing fallbacks caused by a failing backend (with the events that followed them).
2. The engine starts again. `llm/caller.py` answers from the log when it finds the same `call_id`
   with identical messages, and only calls the model for the rest.
3. `recording/event_log.py` checks that every event already written happens again, and appends only
   what is new. Both logs are append-only, so a mismatch (`ReplayMismatch`) loses nothing.

This works because the engine is deterministic: everything random is seeded, and nothing depends on
the wall clock. Snapshots are only for the viewer and the interviews.

A run stops cleanly (`RunStopped` in `errors.py`) when the backend is down or the budget is reached.
`summary.json` says `finished`, `stopped` or `crashed`, what was spent, and the exact models that
answered.

## Interviews

`python -m village.interview runs/<run>` asks every question of `config/interviews/default.yaml` to
every NPC, before the first tick (`snapshots/start.json`) and after the last one.

- The model that played `speak` answers, with the options saved in `run.json`.
- The state is a copy restored from a snapshot (`restored_state`): NPCs do not remember the interview,
  and the run is not changed. Each question is an independent call, so the order has no effect.
- The NPC sees its card, the situation, its opinions, intentions and plan, and the 15 memories that
  best match the question. It is told that nobody will hear its answer, so that a lie to protect itself
  is not mistaken for a mistake.
- It cites the memories behind its answer. Ids that were not shown are dropped and counted. The cited
  memories say if the answer is seeded, exposed or emergent.
- Everything goes to `interviews/<questions file>/` in the run folder: `answers.jsonl`, `report.md`,
  `summary.json`, and a `calls.jsonl` that `rerender.py` never reads. An interrupted interview
  continues when it is started again; a complete one is never overwritten.

`summary.json` has no quality score. `change` compares the words of the two answers of an NPC: with
a temperature above 0, a part of it is chance, not the story. Citing a memory does not prove that the
answer follows from it. Both need a judge.

## Prompts and the dataset

`agents/contexts.py` gathers everything an NPC may know into a context. `agents/prompts/` turns a
context into messages with the pure function `render(task, context, style)`. Contexts are saved in
`calls.jsonl`, so `scripts/rerender.py` can rebuild any prompt in either style. Only the `full`
style lists the legal actions: a student trained on `short` must learn the rules.

## Where things live

| Concept | File |
|---|---|
| Scenario models, situation and facts | `models/content.py`, `config.py` |
| Roles, characters, villages | `models/village.py`, `library.py` |
| LLM outputs and JSON Schemas | `models/llm_io.py` |
| Prompt contexts | `models/contexts.py`, `agents/contexts.py` |
| Prompt texts | `agents/prompts/` |
| Clock, graph, state, actions | `world/` |
| Triggers, activities | `sim/triggers.py`, `sim/activities.py` |
| Decide step | `sim/deciding.py` |
| Conversations, spoken lines | `sim/conversation.py`, `sim/speech.py` |
| Reflection | `sim/reflecting.py` (batch), `agents/reflection.py` (rules) |
| Night | `sim/night.py` |
| Starting facts | `sim/situation.py` |
| Seed tracing | `agents/provenance.py` |
| Everything that enters a memory | `sim/perception.py` |
| Who chooses (LLM today, human later) | `agents/controller.py` |
| Replay, retry, fallback, call logging | `llm/caller.py`, `llm/parsing.py` |
| Budget | `llm/budget.py`, `models/options.py` |
| Interviews | `interview.py`, `interviews/`, `models/interview.py` |
| Resuming | `recording/resume.py`, `errors.py` |
| Embeddings | `agents/embedding.py` |
| Backends | `llm/mock.py`, `llm/openai_compat.py` |
| Logs and metrics | `recording/` |

All paths are under `src/village/`.

## Events

Every line of `events.jsonl` has `seq`, `tick`, `type`, `actors` and `payload`. There is no
wall-clock value. `call_id` links to `calls.jsonl`.

| Type | Payload |
|---|---|
| `run_started` | scenario, seed, ticks, center, locations, houses, npcs (role, workplace, home, sociability, traits) |
| `run_ended` | ticks |
| `run_stopped` | why, detail (at the end of an interrupted run; removed by resuming) |
| `tick_started` | day, time_of_day, positions, activities (at the start of the tick) |
| `activity_started`, `activity_ended` | activity (type, location, start_tick, duration, task, task_kind, ...), time_of_day |
| `activity_interrupted` | activity, remaining, triggers, continued |
| `action` | triggers, was_interrupted, requested, executed, outcome, reason, thought, call_id, intention_id, dropped, seed_ids, exposed_seed_ids |
| `conversation_started` | conversation_id, location, topic, intention_id, seed_ids, exposed_seed_ids |
| `utterance` | conversation_id, turn, text, emotion, whisper, location, overheard_by, noticed_by, mentions_rumor, seed_ids, dropped, call_id |
| `conversation_ended` | conversation_id, turns, why (`ended_by_speaker` or `turn_limit`), ended_by |
| `memory_added`, `memory_refreshed` | memory (the full entry) |
| `rumor_learned` | version (rumor_id, holder, text, learned_from, via, tick) |
| `reflect` | call_id, valid, opinion_changes, intentions, plan, dropped |
| `sleep_started` | location |
| `fact_given` | seed_id, rumor_id, text (before the first tick; the actors know it) |

## Metric definitions

All of them are in `summary.json`, and computed from the logs alone.

- **Decide calls `if_every_tick`**: NPCs x waking ticks, for comparison.
- **Plan slot followed**: the NPC ends at least half of the slot's ticks at its location. The
  activity text cannot be checked.
- **Intention acted on**: at least one executed action names it, `continue` excluded.
  Intentions formed during the last night are left out.
- **Affinity change**: mean absolute change per day over all directed pairs.
- **Rumor spread**: who learned it, from whom, how (`by_via`), when and in which version.
- **Whispers**: count, share of all lines, share with a rumor, observers per whisper.
- **Tasks**: distinct texts per NPC (ignoring case), entropy in bits of the kinds of tasks started,
  share of waking ticks spent on `work`. Imposed rests do not count.
- **`npcs`**: what each NPC did (conversations initiated, whisper rate, time at the tavern), next
  to its role, sociability and traits, to compute correlations across runs. Walking anywhere means
  a tick at the tavern, so the share is also given without stays of a single tick.
- **Invalid outputs**: failed attempts by error type, and calls that ended in a fallback.
  **Invalid references**: well-formed outputs that named something that does not exist.

### Emergent gatherings

Nobody declares a gathering: `recording/gatherings.py` looks for them in the log.

1. An **episode** is a place where at least 3 people stay, the same 3 from one tick to the next,
   for 2 waking ticks or more. Attendees are those who stayed 2 ticks in a row.
2. It is dropped if the place is the workplace of more than half of the attendees.
3. At least 2 attendees need **evidence**: a line naming the place that they said, were told or
   overheard during the 24 ticks before, or a slot of their plan there at that time. "My house" and
   "your house" are understood.
4. Its **origin** comes from the seeds of those lines, of the intentions behind those plan slots,
   and of the last move of each attendee to that place.

This is a heuristic: people often name the tavern without arranging to meet. `co_presence_episodes`,
`at_work` and `without_evidence` show how many episodes each rule keeps or drops.

## How to...

- **add an action**: `ActionType` in `models/llm_io.py`, then `_CHECKS` and `legal_actions` in
  `world/actions.py`, `_apply` in `sim/deciding.py`, the rules in
  `agents/prompts/decide.py`, and the mock.
- **change a prompt**: edit the text in `agents/prompts/`. Old logs then re-render in the new form.
- **add a scenario**: a file in `config/scenarios/` with a `situation` and `facts`. No code.
- **add a role**: an entry in `config/roles.yaml`, characters in `config/characters/pool/`, and a
  location if it has its own workplace. Then fill its slots in the villages. No code.
- **add a character**: a file in `config/characters/pool/`. Never name other characters in it.
- **add an interview question**: an entry in `config/interviews/default.yaml`. No code.
- **add a metric**: a function in `recording/metrics.py` or `recording/behaviour.py`, called in
  `recording/summary.py`.
- **update a diagram**: edit its file in `docs/diagrams/`, then run `scripts/make_diagrams.py`. The
  colours mean: pink LLM, blue code, amber state, green files, grey planned.
