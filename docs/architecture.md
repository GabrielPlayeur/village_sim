# Architecture

The engine has no UI. It reads YAML, runs a tick loop, calls an LLM, and writes logs.
Everything else (viewer, training, evaluation) works from those logs.

## A run is one event

An **event** (`config/events/<id>.yaml`) holds everything a run needs besides the shared world:
eight characters (card, slot, house), who likes whom, and the lore that starts the story
(`situation`, `facts`). Its texts already use names and its facts point at character ids, so the
file reads on its own. `config.py` checks it against the config folder (world, roles, traits,
splits) and builds the configuration of the run. From there on the engine only sees character ids.

Everything is set before the first tick, and nothing comes from outside afterwards. The one exception
is written in the event too: `schedule` lists news for everybody at a set day and hour (6 to 23),
such as "The festival has begun at the tavern" on day 3 at 18. At that hour `sim/situation.py`
adds it to the situation ("Day 3, evening: ...") and gives everyone a background memory of it, which
does not fade and makes them decide at once. Without it, a festival or an assembly announced in the
situation never happened: on the day after, the villagers still waited for "the first tune". An end is announced at 23, before
the night: the reflection of that night then writes intentions for after the festival, instead of
"at the procession", which steered the next day back to a festival that was over. `situation` is
what everybody knows and is in every prompt. The engine adds the roster: "The villagers are
Hilda (guard), Joss (farmer), ... Nobody else lives in the village." Without it, a name made up
in a lie (Tom's "old Wick, the south gate man") was looked for during five days, and the
narrator wrote it on a sack; with it, the lie can be called a lie. The places are listed the same
way ("there is no other place"): a "mill door" born in a lie became the center of two days of
promises to go there. Last comes "At night everyone sleeps at home.", which the engine enforces,
so nobody plans a night watch that cannot happen. `facts` are known by some people only:
`sim/situation.py` makes each one a memory of theirs, tagged with its seed. A fact triggers no
decision by itself. Dates in these texts are absolute, because they are read again days later.

The map is a star: the tavern is the center and everything else is one step away from it, so
going from one leaf to another passes by the tavern. A walk takes one tick, whatever its length. Roles are in `config/roles.yaml`: people with a
profession sleep at their workplace, villagers in their own house.

### How an event is generated

`scripts/build_village.py --seed N` writes `config/events/drafts/<lore>_<N>.yaml`. The same seed
always gives the same file. Once its TODOs are written, it moves to `config/events/`.

1. `building/build.py` picks a lore in `config/lores.yaml` (or `--lore`) and replaces its slots
   (`{guard}`) by names. Consecutive seeds go through every lore of the split, in a shuffled
   order, before one comes back. The cast depends on the seed only, not on the lore.
2. `building/characters.py` (after Esteban's generator) draws a new character per slot from
   `config/generation.yaml`: a first name (which is also its id) and a last name used once, an age
   in the range of the role, a sociability among five levels (the middle one most likely), two or
   three compatible traits, a speech quirk for one in ten, and the knowledge limits of the role.
3. `building/relationships.py` builds **directed** links, so that A may care about B more than B
   about A:
   1. The score of "A about B" is the sum of the matching trait rules of
      `config/relationship_rules.yaml`, plus seeded noise.
   2. Baker and apprentice are always strongly linked. Then each character takes the pairs with the
      largest scores, up to `1 + round(4 x sociability)` strong links (3 for the tavern keeper, who
      knows everyone but mostly mildly). Strong means |affinity| >= 3, and the score gives the sign.
   3. Whoever is the object of a strong feeling has at least a mild one in return, of the same sign.
   4. All pairs of the tavern keeper get at least a mild link. The other pairs are neutral (0).
   5. Notes come from the trait rule that explains the link, else from a template.
4. What only a writer can invent is written `TODO`: backstory, usual day (`routine`), goals, the secret (half of the
   characters, and those the lore asks for), the speech style without a quirk, and the notes of
   the strongest feelings (|affinity| >= 4, `story_from`), whose template is kept as a hint.

A model then replaces the TODOs (`scripts/backstory_prompt.py`, see
[backstories.md](backstories.md)) and `build_village.py --check` says when the file is ready. The
engine refuses a file with a TODO left, unless `--allow-draft` (for mock runs).

A **twin** (`--twin EVENT --lore L`, `twin_event`) keeps the people of a written event (backstories,
traits, secrets, relationships) in another lore; only the goals, and a secret the new lore needs,
become TODO again. Two runs of twins, interviewed, show what the story changed
(`scripts/compare_interviews.py`). `scripts/event_diversity.py` measures how alike a set of events
is, twins excepted.

`config/splits.yaml` keeps lores aside: they only go into events of the test split, and a training
event cannot use them.

## One tick

```
   config/*.yaml                                             runs/<run>/
        |                                                         ^
        v                                                         |
  +-----------+                                          events.jsonl, calls.jsonl,
  | WorldState|  clock, graph, NPCs                      snapshots/, summary.json
  +-----------+                                                   |
        |                                                         |
        |   1  finish activities whose time is up                 |
        v                                                         |
   is it night? --yes--> first night tick: reflect (LLM batch)    |
        |                then walk home, sleep ------------------>|
        no                                                        |
        |   2  collect triggers: who must decide, and why         |
        |   3  decide (LLM batch), check, execute in random order |
        |   4  examine: narrate what close looks find (LLM batch) |
        |   5  conversations: speak (one LLM batch per turn)      |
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
| `missed` | lost a race earlier in the same tick (see below) |
| `invited` | someone here asks to go somewhere or do a task together (see Walking) |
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
| `illegal` | impossible from the start | rest for one tick (one exception below) |
| `fallback` | the model gave no usable output | rest for one tick |
| `conflict` | lost a race | keep the current activity, or choose again at once |
| `interrupted` | drawn into a conversation, taken along by someone, or replaced by the answer to an invitation (`invited`) | keep the current activity, or stay free |

A rest imposed this way is not a choice, so nobody sees it or remembers it.

The engine settles the choices of a tick in a random order, so two NPCs may want the same
person. A loser that has no activity to go back to is not made to rest: it is asked again in the
same tick (`attempt: 2` in its `action` event, call id `decide-<tick>-<npc>-2`), with a `missed`
trigger such as "You wanted to talk to Greta, but Greta is now talking with Tom.". Its prompt
then shows who is talking with whom ("Now: talking with Tom."), and such people are no longer
legal targets. There is no third call: if the second choice also loses a race, the NPC stays free
(`executed: null`) until the next tick; choosing someone shown as busy is `illegal`
(`target_busy`).

One illegal choice also gets this second call: a `go_to` whose target is already here
(`already_here`). The model means "talk to them" or "take them somewhere"; it is told "Mara is
here: talk_to Mara, or go_to a place with Mara among the companions.". In one 3-day run this
mistake made 14 imposed rests, three of them in a row for the same NPC.

There are four actions: `continue`, `go_to` (any place, or a person), `talk_to` (with a topic, cut at 10
words: it is repeated in memories and day lines) and `do_task` (free text of at most 12 words, a
kind, 1 to 8 ticks); `go_to` and `do_task` may ask `companions` along (see below). `talk_to`
also takes the target `everyone` (see "Who hears what"). The engine does not judge whether a task makes sense: a judge can
do it later from the log.

Call ids say which call it was: `decide-<tick>-<npc>` for the first round, `-2` for the second,
and `-invited` for an answer to an invitation (`decide-<tick>-<npc>-invited`); a summary is
`summarize-<conversation id>`.

## Walking, alone or together

`go_to` names any place (`sim/walking.py`), or a person who is not here (`target`): the walk
then leads to where that person is when it is settled, even if they set off earlier in the same
tick. Villagers know their village: in a 7-day pilot, 89% of the walks NPCs chose were to find or fetch someone, and 35% of all walks led back where they started
(`destination` in `world/actions.py`; the logged
`executed.location` is the place reached). A target who is already here, with a place given,
means "go there with them": that is how invitations were answered (`go_to` with the one who asks
as target), and taking it as "walk to them" made 44 illegal walks and imposed rests in one run. The village is small: the walkers are there within
the tick, whatever the distance, and decide again at the next one. Everybody sees them leave
("<name> left for <destination>."), pass by the places on the way ("<name> passed by on the
way to <destination>.") and arrive ("<name> arrived from <place>."); people at the destination
see them as "Now: just arrived from the bakery with Tom.".

### Doing something together

`go_to` and `do_task` take `companions`: people here, awake and not in a conversation, asked to
come along or join in (`check_companion`: `companion_not_here`, `companion_asleep`,
`companion_busy`). Nobody is asked from afar. Nobody is taken along without wanting it, and a
request is never set aside for a talk, which would only start the same conversation again:

1. requests are settled first in each round, in random order among themselves; nobody is in two
   requests;
2. every companion is asked at once, in the same round, with the reason: "Mara asks you to go to
   the farm together. Mara's reason: \"...\"", then what saying yes would cost ("Saying yes means
   leaving mending a coat (7h left)." or the plan of the hour) and "You are free to refuse."
   (trigger `invited`): without the cost, 151 of 155 invitations were accepted. This answer replaces any choice
   it made in the same round (logged `interrupted`, `invited`). Only a companion that already
   chose the same with the asker (the same walk, or a task with them) is not asked;
3. accepting is answering with a joint action with the asker: the asker leads, and everyone who
   accepted comes (`interrupted`, `taken_along`);
4. a refusal is carried out as answered, before the other decisions. If nobody accepted, the
   asker lost a race (`conflict`, `companion_declined`), learns what the others are doing and
   chooses again.

Then they walk together, or do the same task for the same time; people see "Mara and Tom left
for the farm." or "Mara is fixing the cart with Tom at the tavern.".

### Agreed in a conversation

A `speak` line may also `propose` a joint action for right after the conversation (`go_to` a
place, or a `do_task`), not on the last line. The partner's next line answers with `come_along`: true only to go or do it together (letting the other go alone is false). If
it accepts, the conversation ends (`why: agreed`) and the next tick is locked: neither is asked
anything (no decide call, its triggers wait), and the engine carries the action out with the one
who proposed it leading (`action` event with `reason: agreed`, `call_id: null` and `agreed_in`,
the call id of the accepting line). A refusal lets the conversation go on. Night cancels an
agreement.

Conversations last at most 6 lines (`max_turns`), and the `speak` rules ask to end one once it has
done its job: said what one came to say, agreed on something, or going round in circles.

## Tasks are independent but visible

A task runs for its duration and changes no relationship by itself. Everybody present when it
starts, or who arrives while it runs, remembers "<name> is <task> at <place>". The actor
remembers "I finished <task>", or "I left <task> unfinished" if it drops it. Being talked to does
not stop a task. Starting a conversation does not stop it either: the task is put aside
(`pause_task`) and goes on after the conversation, with one hour less (`resume_task`); only moving
away or starting another task abandons it. A paused task does not survive the night.

## Close looks: the narrator says what a thing shows

Villagers invent things in their talk: a ledger with a damp page, a sealed sack. Then they wait
for someone to say what is inside, and nobody dares, since nothing in their prompt says it. In
one five-day pilot, the whole village asked every day to "read the damp leaf at first light":
150 actions about the ledger, and the story stood still from day 2.

A `do_task` may name a thing in `examine` ("Tom's ledger"). The hour the task begins, the
**narrator** (`sim/examining.py`, prompt `agents/prompts/narrate.py`) says in one or two
concrete sentences what is found. It sees the situation, the true starting facts (secret ones
included), the earlier findings and the summaries of recent conversations that name the thing;
never anyone's memories or opinions, so that the truth does not follow the suspicions of the
one who looks. Only the villagers of the roster exist: a name made up in talk is never written
on a sack or a page. The finding is then true for good:

- it is kept in `WorldState.findings`, by thing (`thing_key`: "The Ledger." and "the ledger"
  are the same); a second look shows the same, without a call;
- the one who looks remembers "I examined Tom's ledger: ...", everyone awake there "Mara
  examined Tom's ledger: ..." (kind `finding`, importance 6: talked about, without the whole
  room turning at once). A finding does not fade in memory, like a background memory: it is
  what one saw, not gossip. Kept as an `own_action` (which counts half) and fading, the
  examiner of a cart had the finding in none of its prompts the next day. The seeds of the facts it speaks of are kept, so a finding can spread a fact;
- an empty answer (a failed call) means "nothing clear": nothing is kept, and the thing can be
  examined again.

What people then say about it is up to them: the examiner may keep quiet, lie or accuse. The
narrator runs before the conversations, so that a finding can be told the same hour.

## Work leaves traces

Nobody is told to work, but a job left undone is seen (`sim/duties.py`). A role may have a
`neglected` text in `config/roles.yaml`. At the end of each morning and each afternoon, someone
of such a role who spent no hour on work or craft in that period (talking with someone at one's
own workplace counts) is noticed by everybody awake at their workplace and at the center:
"There was no fresh bread at the bakery this morning: Bram did not bake." (an observation of
importance 5, so material for talk rather than an interruption). Villagers have no such duty.
`duties: false` in the settings turns it off.

## Who hears what

Lines are logged as they are said (`utterance`), but memories are written once, when the
conversation ends (`remember_conversation` in `sim/speech.py`). A memory per line would fill
everybody's memory with talk, so that talk would be all their prompts show.

| | What they remember |
|---|---|
| the one who started it | one memory: 'I went to talk with Y about <topic>. <summary>' |
| the other | one memory: 'X came to talk with me. <summary>' |
| everybody else here | at most 2 lines, those that carried a fact new to them first, then those that named them: 'I overheard X and Y: X: "..."'; nothing if there are none |
| | a whisper is never overheard, only noticed: "X whispered something to Y." |

**Speaking to everyone.** A conversation is always between two people, so a confession or an
accusation "before all" was impossible: in a 7-day pilot, the same public reading stayed planned
for five nights. `talk_to` with the target `everyone` (legal with at least two people here,
`MIN_AUDIENCE`) is one line said aloud to all who are here: one `speak` call whose context has
no partner but an `audience`, no answer in that hour, no whisper, no proposal. Everyone still
here when it is said remembers it in full, as said to them: 'Mara said to everyone at the
tavern: "..."' (kind `heard`, 5, or 6 if it brings them a fact: never an interruption, or the
whole room would turn to the speaker at once and all but one lose the race); the speaker
remembers 'I said to everyone at ...'. Each one reacts at its next decision, if it wants to. When several speak to everyone at the same
place in the same tick, they take turns: each sees the lines said before it ("Just said aloud
here, before you:"), so a gathering is a scene, not seven monologues written at once. Those who walked away in the meantime do not hear it; with nobody left,
nothing is said. The `utterance` event has `to_everyone: true` and `heard_by`. Nobody can start
a conversation with the speaker in that hour ("Now: speaking to everyone here").

The summary comes from one `summarize` call per conversation of at least `summary_min_lines`
lines (3), all the conversations of a tick in one batch. Its prompt has no character card and
no memory: only the place, the two names, the topic and the lines, whispers marked. It asks for 2
or 3 short sentences, at most 50 words, in the third person: only what will matter later (news
passed on, promises, agreements, refusals, lies), whispers marked. Models write longer than
asked, so the engine cuts a summary of more than 60 words after its last full sentence
(`MAX_SUMMARY_WORDS`). A shorter conversation, or a failed summary,
is kept word for word ('Me: "..." Y: "..."', whispers marked `(whispering)`). Bystanders keep
the exact words they caught (`MAX_OVERHEARD_LINES` = 2): what they catch depends on what each
one already knew, and the exact words show how a rumor changes. The participants' memory has kind `heard` (`whispered` if a
whispered line brought them news, `conversation` if the other one said nothing); its seeds and
importance come from the lines, whatever the summary says. `conversation_ended` holds the summary
and its call id. Summarizing costs one small call per conversation, and saves several hundred
tokens in every later prompt that shows the memory.

There are no rumors as such: what someone hears is a memory like any other. A line carries the
seeds of the memories its speaker cites (`because_memory_ids` of `speak`, only among those its
prompt showed) and of the reason the conversation was started for, but only those whose fact its
words still speak of (see Provenance). Seeds follow the same paths as the words, and also the
noticed whisper: leaving a bystander's memory untagged would make what it causes look emergent.
A memory that brings a fact one did not know yet is more important (overheard 6, heard 8,
whispered 9) than ordinary words. Overhearing one's own name counts 6, below the interruption
threshold (7): at 8, in a 7-day pilot, 413 of 415 interruptions came from it, one talk at the
tavern set off the next, and work fell to 11% of the hours.

## Memory and social life

- **Memories** (`agents/memory.py`) are ranked by recency + importance + relevance
  (`agents/retrieval.py`). Relevance is keyword overlap, or embeddings with
  `--embeddings` (one vector per text, computed when the memory is written). The NPC's own
  actions count half. Recency is 0.98 per tick of age (half after about 34 hours): 0.99 was
  tried, and replayed on two pilots it kept older chatter that pushed the important memories
  out. Background memories (what an NPC knew before the story) and findings do not fade: without that, the
  scenario's secret was never recalled after day 1 and the NPC who knew it wrote, on night 2,
  that the guard might be honest. The query is the moment (place, people here, triggers; for
  `speak`, the partner, topic and last line) plus the NPC's active intentions, so that memories
  about what it is after come back days later. An identical memory is refreshed (recent again,
  highest importance, merged seeds) instead of repeated, and never interrupts twice.
- **Normalized scores** (`--normalize-memory`, off by default): each of the three parts is
  stretched to 0..1 over the candidates before weighting, so that equal weights mean equal say.
  Raw keyword relevance is mostly below 0.15, so it hardly counts. Replayed on two pilots, it did
  not keep more knowledge, so it stays off until a run says otherwise.
- **Does memory last?** `analyse_run.py --only memory` gives, per day, the share of recalled
  memories from earlier days, and how often an NPC who learnt a fact or a narrator's finding on
  an earlier day still has it in its prompt, in any words: a finding usually comes back retold
  by others in a newer memory that outranks the first one. `reflect` sees only the day's
  memories; what it carries over are opinions and intentions ("Walk the north rut" came from a
  finding).
- **Importance** is a heuristic per kind, in `models/memory.py`. Overhearing a line with one's own
  name in it is worth keeping, not an interruption.
- **Last seen**: at the end of each waking hour, everyone notes who is with them
  (`see_each_other` in `sim/perception.py`); seeing someone walk away records where they went.
  People elsewhere are shown with it: "Last seen at the bakery, 2h ago." or "Last seen leaving
  for the farm, just now."; people here never are, since they stand in front of the NPC. Without
  it, NPCs spent 40% of their hours walking, many of them searching for someone.
- **Opinions** of everybody the NPC is not neutral about, and active **intentions**, are always in
  the prompts. Opinions, intentions and **plans** are changed only by `reflect`
  (`agents/reflection.py`). A person or place written by its display name ("Mara", "the Copper Kettle tavern") is taken for its id; other invalid ids are dropped and counted. The reflect prompt asks to drop
  an intention that is done or no longer possible: otherwise a confession already made three
  times stayed an intention for five nights.

## Provenance: seeded, exposed or emergent

Every starting fact is a seed (`seed_1`, `seed_2`, ...). Intentions and actions are
classified in three buckets (`models/provenance.py`):

- **seeded**: a seed is a traced cause. For an intention, a cited memory or the intention it
  continues. For an action, the intention it serves or what triggered the decision.
- **exposed**: a seed was visible in the prompt but is not a traced cause.
- **emergent**: neither.

Seeds travel through memories: lines that cite a seeded memory, the initiator's lines in a
seeded conversation, and what people see. Routine actions (`go_to`, `do_task`) pass a seed on only
when they serve a seeded intention.

A memory or a line keeps a seed only if its words still speak of the fact (`still_mentioned` in
`agents/provenance.py`): at least 30% of the fact's keywords, and 2 at least, compared by their
first 5 letters ("smugglers" matches "smuggling"). The check is in `remember`, so it holds for
every memory, and for the seeds of each line. Without it, a summary or a walk seen in passing
carried every seed behind it, citing it passed them all on again, and in a 7-day pilot 1,491 of
1,550 lines carried the first fact, whatever they said. A fact retold in other words is missed:
the planned LLM judge is the check for that.

Limits to state in the report: influence through opinion notes, or through lines where the model
did not cite the memory it passes on, is not traced. Exposure also grows over time. An event of
the `quiet` lore, without situation or facts, is the clean reference. The situation everybody knows is not traced.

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

The dataset has five tasks: `decide`, `speak`, `reflect`, `summarize` and `narrate`. The student
summarizes too: small models tend to drop or invent details, and a lost fact would spread through
every later memory. `interview` calls stay out of it.

`narrate` is in the dataset too (decision of December 2026), although it has few examples (a few
per run) and is a referee's job rather than a villager's. **This choice can be changed** if the
students narrate badly at evaluation (vague findings, findings that contradict the facts): the
narrator would then stay on a bigger model (the 9B student or the teacher) while the students
play the villagers. Dropping it from the dataset needs no code change:
`scripts/build_dataset.py --tasks decide speak reflect summarize`.

The `decide` prompt also gives facts about the moment, never advice: the exact hour, what each
person present is doing ("Now: kneading dough."), and the NPC's own day so far ("Your day so far:
2h of work. You talked with Hilda (the theft at 9:00, the cart at 11:00) and Tom (the cart at
10:00)."), counted in `NpcState.today` and reset every morning. Seeing that one has already
talked twice with Hilda about the theft is a fact, not an order to stop. The card
holds the character's usual day (`routine`), written with the backstory to fit the traits.

Prompts are ordered for **prefix caching** (vLLM and most APIs reuse the computation of an
identical beginning): first the rules and the answer format (the same for every call of a task),
then the places and the situation (the same for every NPC of a run), then the NPC's card, its
workplace and home, and only then what changes, from the slowest to the fastest: intentions and
plan, opinions, memories, and the present moment (time, place, people here, why now, legal
actions). Ids are shown only where the answer may use them.

`calls.jsonl` records for every call the prompt tokens, the part read from the cache
(`cached_tokens`), the output tokens, whether the model reasoned (`thinking`, which must stay
false), the model asked for and the exact `served_model`. `summary.json` averages them per task
(`token_usage`).

## Where things live

| Concept | File |
|---|---|
| Event files, lores, generation options | `models/event.py`, `config.py` |
| Situation, facts, settings | `models/content.py` |
| Roles, characters, villages | `models/village.py`, `library.py` |
| Event generation | `building/`, `models/rules.py`, `scripts/build_village.py` |
| LLM outputs and JSON Schemas | `models/llm_io.py` |
| Prompt contexts | `models/contexts.py`, `agents/contexts.py` |
| Prompt texts | `agents/prompts/` |
| Clock, graph, state, actions | `world/` |
| Triggers, activities | `sim/triggers.py`, `sim/activities.py` |
| Decide step | `sim/deciding.py` |
| Close looks (narrator) | `sim/examining.py`, `agents/prompts/narrate.py` |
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
| Graphic replay (reads the logs only) | `visual_replay/` (`story.py`: logs to moments and steps) |

All paths are under `src/village/`.

## Events

Every line of `events.jsonl` has `seq`, `tick`, `type`, `actors` and `payload`. There is no
wall-clock value. `call_id` links to `calls.jsonl`.

| Type | Payload |
|---|---|
| `run_started` | scenario (the event id), seed, ticks, center, locations, houses, npcs (role, workplace, home, sociability, traits) |
| `run_ended` | ticks |
| `run_stopped` | why, detail (at the end of an interrupted run; removed by resuming) |
| `tick_started` | day, time_of_day, positions, activities (at the start of the tick) |
| `activity_started`, `activity_ended` | activity (type, location, start_tick, duration, task, task_kind, ...), time_of_day |
| `activity_interrupted` | activity, remaining, triggers, continued |
| `action` | triggers, was_interrupted, requested, executed (null: stayed free), outcome, reason, thought, call_id (null when agreed in a conversation), agreed_in, intention_id, attempt, dropped, seed_ids, exposed_seed_ids |
| `conversation_started` | conversation_id, location, topic, intention_id, seed_ids, exposed_seed_ids |
| `utterance` | conversation_id, turn, text, emotion, whisper, location, overheard_by, noticed_by, because_memory_ids, seed_ids, dropped, call_id, propose, come_along; a line said to everyone has conversation_id null, to_everyone true, heard_by, topic, intention_id |
| `conversation_ended` | conversation_id, turns, why (`agreed`, `ended_by_speaker` or `turn_limit`), ended_by, summary, summary_call_id (null when kept word for word) |
| `memory_added`, `memory_refreshed` | memory (the full entry) |
| `reflect` | call_id, valid, opinion_changes, intentions, plan, dropped |
| `examined` | thing, key, finding (null: nothing clear), call_id (null when known before or nothing found); actors: the examiner, then everyone who saw it |
| `sleep_started` | location |
| `fact_given` | seed_id, text (before the first tick; the actors know it) |
| `duty_neglected` | period, text, noticed_by (at the first tick after the morning or the afternoon) |

## Metric definitions

All of them are in `summary.json`, and computed from the logs alone.

- **Decide calls `if_every_tick`**: NPCs x waking ticks, for comparison.
- **Plan slot followed**: the NPC ends at least half of the slot's ticks at its location. The
  activity text cannot be checked.
- **Intention acted on**: at least one executed action names it, `continue` excluded.
  Intentions formed during the last night are left out.
- **Affinity change**: mean absolute change per day over all directed pairs.
- **Fact spread** (`facts`): for each starting fact, the first memory of each NPC that carries
  its seed and comes from words: from whom, how (`by_via`: start, told, whispered, overheard),
  when, and in which words.
- **Whispers**: count, share of all lines, share carrying a fact, observers per whisper.
- **Token usage**: mean prompt, cached and output tokens per call and task, and calls with thinking.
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
- **add a lore**: an entry in `config/lores.yaml` with a `situation`, `facts` and a `brief`. No code.
- **add an event**: `scripts/build_village.py`, then fill its TODOs (see `docs/backstories.md`).
- **add a role**: an entry in `config/roles.yaml` and in `config/generation.yaml`, and a location if
  it has its own workplace. Then rebuild the events. No code.
- **add an interview question**: an entry in `config/interviews/default.yaml`. No code.
- **add a metric**: a function in `recording/metrics.py` or `recording/behaviour.py`, called in
  `recording/summary.py`.
- **update a diagram**: edit its file in `docs/diagrams/`, then run `scripts/make_diagrams.py`. The
  colours mean: pink LLM, blue code, amber state, green files, grey planned.
