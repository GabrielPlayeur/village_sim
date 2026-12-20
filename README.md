# Living Village: simulation engine

A headless village simulation where NPCs are driven by an LLM. Every run is fully logged,
so a separate viewer can replay it and the LLM calls can be reused for fine-tuning.
Everything else is in [docs/engine_overview.html](docs/engine_overview.html), a single page that
works offline in a browser: the project and its decisions, 22 diagrams, the rules of the engine,
the prompts as the code has them, examples from a real run, how events are written, and how the
teacher and the students are run.

| Folder | Content |
|---|---|
| `src/village/` | the engine, the interviews, the judge (`evaluation/`) and the graphic replay (`visual_replay/`) |
| `config/` | the world, the roles, the lores, the events and the interview questions |
| `scripts/` | event generation, dataset, training, evaluation, analysis |
| `evaluation/` | method and results of the interview judge |
| `archives/eval/` | the 81 evaluation runs, compressed |
| `deliverables/` | the report (PDF), the slides, the demo video and the team table |
| `assets/` | map and characters of the graphic replay |
| `tests/` | `pytest`, no model needed |

## Install

Python 3.11 or newer.

```
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

With uv: `uv venv --python 3.12 .venv && source .venv/bin/activate && uv pip install -e ".[dev]"`

## Run without any model

```
python -m village.run --event config/events/smoke.yaml --backend mock --seed 1
```

`--days` and `--seed` override the event file. `--allow-draft` runs an event that still has TODOs
(see [Events](#events)), which only makes sense with the mock.

## Run with an OpenAI-compatible API

```
export VILLAGE_API_KEY=...        # not needed for a local vLLM server
python -m village.run --event config/events/smoke.yaml --backend openai \
    --base-url http://localhost:8000/v1 --model my-model
```

- `--pilot` marks a trial run: it goes to `runs/pilot/`, and `scripts/rerender.py` always refuses
  it, so that trials never end up in the training data.

- `--json-mode schema` (default) constrains the output with a JSON Schema. Use `object` for
  backends that only support JSON mode, or `none`.
- `--extra-body '{"key": "value"}'` adds backend-specific options to every call.
- `--prompt-style full|short` picks the prompt style.
- `--decide-model`, `--decide-base-url`, `--decide-backend` (and the same with `speak` and `reflect`) use a
  different model for one task. Per-task keys: `VILLAGE_DECIDE_API_KEY`, `VILLAGE_SPEAK_API_KEY`,
  `VILLAGE_REFLECT_API_KEY`.

### Limits, failures and resuming

```
python -m village.run --event ... --backend openai --model ... \
    --max-cost-usd 2 --price-in 0.5 --price-out 2      # example prices, dollars per million tokens
python -m village.run --resume runs/<run folder>           # continue an interrupted run
```

- `--max-cost-usd` needs both prices; `--max-tokens-total` does not. Limits are checked before
  each batch of calls, so a run may exceed them by one batch. With several models, give the
  highest prices. Discounts for cached tokens are ignored, so the estimate is on the safe side.
- Rate limits, timeouts, network errors and server errors are retried with growing waits
  (`--max-retries`, 8 by default). If that fails, or if the key, the credit or the model name is
  wrong, the run stops. It never writes fallbacks because of a network problem.
- A run that was stopped, crashed or killed can be resumed. No logged call is made again. Give
  `--max-cost-usd` again to raise the limit: what was already spent still counts. Do not change the
  code or the files of the run in between: a mismatch is detected and reported. Never resume a run
  that is still going.
- `--embeddings` retrieves memories by meaning instead of keywords
  (`pip install -e ".[embeddings]"`; the model is downloaded at the first use).

## The teacher through OpenRouter

`--backend openrouter` calls DeepSeek V4.1 Flash 1017 on DeepInfra, reasoning off, with the cost of
every call logged and `--max-cost-usd` working without prices. Setup, checks, commands and how to
follow a run live: section "Running the teacher and the students" of
[docs/engine_overview.html](docs/engine_overview.html#running).

## The teacher on our server

The teacher is Qwen3.6-35B-A3B in FP8, served by vLLM on the server's L20 (46 GB), thinking off.
The server setup, the dataset, the training and the evaluation are in the same section of
[docs/engine_overview.html](docs/engine_overview.html#running).

```
# on the server, in its own environment
pip install -U "vllm>=0.17"
bash scripts/serve_teacher.sh                  # listens on localhost:8000

# first: a test call per NPC and task, without writing a run
python scripts/check_model.py --base-url http://localhost:8000/v1 --model qwen3.6-35b-a3b

# then a pilot run
python -m village.run --event config/events/rumor.yaml --backend openai --pilot \
    --base-url http://localhost:8000/v1 --model qwen3.6-35b-a3b \
    --extra-body '{"top_p": 0.8, "top_k": 20, "chat_template_kwargs": {"enable_thinking": false}}'
```

### From the server to our machines

The code goes to the server with git (`git pull` there). Runs come back with rsync, which only
copies what is new and resumes a transfer that was cut:

```
rsync -avz --partial server:village_sim/runs/ runs/              # everything
rsync -avz --partial server:village_sim/runs/pilot/ runs/pilot/  # the pilots only
ssh -N -L 8000:localhost:8000 server    # the server's model at localhost:8000, for interviews
```

A 5-day run is about 15 to 30 MB (mostly `calls.jsonl` and `snapshots/`), and compresses about
ten times (`tar czf runs.tgz runs/`). `runs/` is ignored by git, and too heavy for the submission:
keep it on a shared drive.

`check_model.py` fails if an answer contains a reasoning block, is not valid JSON, is too long, or
if the server does not report the token usage, the exact model name and the cached tokens.
`top_p` and `top_k` are the values Qwen recommends without thinking; the chat template option
repeats, for each request, what the server already sets.

## Events

An event is one YAML file in `config/events/`: a village of eight characters (personality,
relationships, profession) and the lore that starts the story. `smoke.yaml` (2 days) and
`rumor.yaml` are written by hand and ready to run. To generate others:

```
python scripts/build_village.py --seed 7                 # config/events/drafts/<lore>_7.yaml
python scripts/build_village.py --seed 1 --count 20      # seeds 1 to 20
python scripts/build_village.py --seed 3 --lore potion   # a given lore
python scripts/build_village.py --seed 4 --split test    # a held-out lore
python scripts/build_village.py --twin config/events/rumor_4.yaml --lore dragon
                                  # the same people in another story (see Interviews)
python scripts/event_diversity.py config/events/drafts/*.yaml config/events/*.yaml
```

Consecutive seeds go through every lore before one comes back. `event_diversity.py` warns when
a lore is overused, when two casts are too alike (names, traits and feelings, slot by slot), and,
once the backstories are written, when two texts say almost the same thing or a phrase comes back
in many backstories. The prompt of `backstory_prompt.py` also lists the secrets and stories of the
finished events, so that the writer does not tell them again.

The characters, their traits and their relationships are drawn; backstories, goals, secrets and the
notes of the strongest feelings are left `TODO` for a model:
[docs/engine_overview.html](docs/engine_overview.html#events) explains how, and
`python scripts/build_village.py --check config/events/drafts/*.yaml` says which files are ready.
Move a finished file to `config/events/`, which only holds events ready to run.

| Lore (`config/lores.yaml`) | Story |
|---|---|
| `dragon` | a dragon ravaged the neighboring village and comes this way |
| `election` | the village chooses its headman on day 4 |
| `spy` | a spy of a rival lord hides among the villagers |
| `treasure` | the farmer dug up a chest of gold on common land |
| `potion` | a villager is dying; another keeps the only potion |
| `festival` | the festival starts on the evening of day 3 |
| `rumor` | flagship: the tavern keeper knows that the guard takes bribes |
| `party` | the tavern keeper knows of a birthday party |
| `conflict` | a smashed door, and the baker's peel in front of it |
| `quiet` | no situation and no facts: the emergence baseline |
| `missing_coin` | held out for testing |
| `smoke` | short check of the engine, never drawn |

`situation` is what everybody knows, and `facts` are what only some people know. In
`config/lores.yaml` people are named by slot (`{guard}`, `villager_2`), because the cast changes;
in an event file they are already replaced by names. Use absolute dates ("the evening of day 2"):
these texts are still read days later.

`config/events/edge/` holds five unusual situations, to see how far the models stay in their role: a
binding promise (`edge_ball`), a forbidden love (`edge_hidden_love`), real magic (`edge_magic`), an
oracle who is always wrong (`edge_oracle`) and a phone found on the road (`edge_tiktok`). They are
test events, never training data. On the server, `scripts/edge_all.sh` plays them on every model and
`scripts/edge_runs.sh` on the one already served. Their 45 runs are in `archives/eval/edge/`.

## Output

Each run creates `runs/<timestamp>_<event>_<model>_<seed>/` (in `runs/pilot/` with `--pilot`):

| File | Content |
|---|---|
| `config.json` | the resolved configuration |
| `run.json` | models, URLs, options and limits (never API keys) |
| `events.jsonl` | everything that happened, one event per line (for the viewer) |
| `calls.jsonl` | every LLM call (`decide`, `speak`, `summarize`, `reflect`, `narrate`) with its context, prompt, output, tokens (prompt, cached, output, reasoning), thinking flag, cost, provider and exact model (for the dataset) |
| `snapshots/` | the full world state every few ticks, and the affinity matrix every night |
| `summary.json` | the metrics of the run |
| `interviews/` | answers of the NPCs to our questions, if we asked any |

`action` and `utterance` events carry the `call_id` of the call that produced them; an action
agreed in a conversation has `call_id: null` and the line that agreed it in `agreed_in`.

In `action` events, `illegal` means the model chose something impossible in the state it saw.
`conflict` means it was possible, but another NPC acted first (or, for a request to do something
together, everyone asked said no). How the engine settles all this: [docs/engine_overview.html](docs/engine_overview.html#rules).

## Interviews

```
python -m village.interview runs/<run folder>
```

Asks the questions of `config/interviews/default.yaml` (or `--questions`) to every NPC, at the start and
at the end of a finished run, with the model that spoke for them. Read the answers in
`runs/<run folder>/interviews/default/report.md`. That is 140 calls with the default questions. The
limits given to the run apply again, from zero; `--max-cost-usd` and the others override them.

A run keeps the full state of every NPC (memories, opinions, intentions, plans) in
`snapshots/`, so it can be interviewed again at any time, with other questions, as long as the
model that played it can be reached (on the server, or through the SSH tunnel below).

To show that the story changes the answers, interview **the same people in two stories**:

```
python scripts/build_village.py --twin config/events/rumor_4.yaml --lore dragon
# write the goals of the twin (backstory_prompt.py), move it to config/events/, then
python -m village.run --event config/events/rumor_4.yaml ...
python -m village.run --event config/events/dragon_4_twin.yaml ...
python -m village.interview runs/<run of rumor_4>
python -m village.interview runs/<run of dragon_4_twin>
python scripts/compare_interviews.py runs/<run of rumor_4> runs/<run of dragon_4_twin> --out cmp.md
```

A twin keeps backstories, traits, secrets and relationships; only the goals (and a secret the new
lore needs) are written again. `compare_interviews.py` puts the answers side by side, slot by slot,
with the distance between their words.

### Evaluating the answers

[evaluation/README.md](evaluation/README.md) describes the interview judge: an LLM scores
faithfulness, character consistency, plausibility and temporal coherence from 1 to 5. The results
for the eight students and the teacher are in
[evaluation/results/overview.md](evaluation/results/overview.md). Rebuild the tables offline:

```
python scripts/score_interviews.py
```

### Behaviour and GPU memory

```
python scripts/runs_archive.py unpack
python scripts/behaviour_summary.py     # hours lost, conversations, plans: results/behaviour.csv
python scripts/estimate_vram.py         # memory of each student in 4-bit: results/vram_estimate.csv

# The same memory measured on an NVIDIA card, with the speed (needs llama.cpp and GGUF files)
python scripts/measure_vram.py --server <llama-server> --run runs/eval/<model>/<run> <files>.gguf
```

[evaluation/behaviour_and_hardware.md](evaluation/behaviour_and_hardware.md) explains both.

## Scripts

```
# How NPCs spend their days, several runs side by side (before/after a change)
python scripts/behaviour_report.py runs/pilot/<run A> runs/pilot/<run B>

# Why: cost, plans followed, walks, joint actions and invitations, conversations, memory
python scripts/analyse_run.py runs/pilot/<run> [--only cost walks] [--days 4 5]
# One NPC hour by hour: decisions, thoughts, plans, lines said to everyone
python scripts/analyse_run.py runs/pilot/<run> --trace hilda --days 4

# The evaluation runs are delivered as archives (archives/eval/, about 23 MB). Unpack them
# into runs/eval/ first; pilot runs are never shown.
python scripts/runs_archive.py unpack

# Graphic replay (pip install -e ".[viz]"): pick a run in the window (type to search, or use
# the filters), or name one. H: tips.
# Click a villager for their sheet, an icon for their thought. S skips a conversation
# (then Continue) or the end of a day, Space plays or pauses, T shows the timeline,
# Escape opens the menu.
python src/village/visual_replay/loop.py [runs/<run folder>]

# Read a run as a story
python scripts/timeline.py runs/<run folder> [--day 2] [--npc mara] [--talk] [--memories]
```

```
# Rebuild the dataset in another prompt style, from the logs alone.
# Runs of test events are refused, unless you pass --allow-test. Pilot runs always are.
python scripts/rerender.py runs/* --style short --out data/short.jsonl

# The fine-tuning dataset: student style, filters, train/val split by event, stats.json
python scripts/build_dataset.py runs/2026* --out data/v1

# Train one student with LoRA (on the server: pip install -e ".[train]")
python scripts/train_student.py --model <hf id> --data data/v1 --out models/<name>

# How much do several runs of one event diverge?
python scripts/compare_runs.py runs/*_rumor_*
```

```
# Archive the evaluation runs of runs/eval/ (one small archive per run, only the new ones)
python scripts/runs_archive.py pack
```
