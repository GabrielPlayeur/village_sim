# Living Village: simulation engine

A headless village simulation where NPCs are driven by an LLM. Every run is fully logged,
so a separate viewer can replay it and the LLM calls can be reused for fine-tuning.
The project plan is in [docs/plan.md](docs/plan.md), and the code is explained in
[docs/architecture.md](docs/architecture.md). For a visual tour, open
[docs/engine_overview.html](docs/engine_overview.html) in a browser (it works offline), or read
the diagrams in [docs/diagrams/](docs/diagrams/).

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
python -m village.run --scenario config/scenarios/smoke.yaml --backend mock --seed 1
```

`--days` and `--seed` override the scenario file.

## Run with an OpenAI-compatible API

```
export VILLAGE_API_KEY=...        # not needed for a local vLLM server
python -m village.run --scenario config/scenarios/smoke.yaml --backend openai \
    --base-url http://localhost:8000/v1 --model my-model
```

- `--json-mode schema` (default) constrains the output with a JSON Schema. Use `object` for
  backends that only support JSON mode, or `none`.
- `--extra-body '{"key": "value"}'` adds backend-specific options to every call.
- `--prompt-style full|short` picks the prompt style.
- `--decide-model`, `--decide-base-url`, `--decide-backend` (and the same with `speak` and `reflect`) use a
  different model for one task. Per-task keys: `VILLAGE_DECIDE_API_KEY`, `VILLAGE_SPEAK_API_KEY`,
  `VILLAGE_REFLECT_API_KEY`.

### Limits, failures and resuming

```
python -m village.run --scenario ... --backend openai --model ... \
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

## Villages

A run needs a scenario and a village: who fills each slot, in which house, and who likes whom.
`config/villages/default.yaml` is used unless you give another one with `--village`. Characters are in
`config/characters/pool/`. Generating characters and relationships is developed separately.

## Scenarios

| File in `config/scenarios/` | Story |
|---|---|
| `smoke.yaml` | 2 days, a situation and two facts: checks that the engine works |
| `baseline.yaml` | no situation and no facts: the emergence baseline |
| `rumor.yaml` | flagship: the tavern keeper knows a secret about the guard |
| `party.yaml` | one person plans a party |
| `conflict.yaml` | a smashed door sets a villager and the baker against each other |
| `missing_coin.yaml` | held out for testing |

A scenario defines the starting situation; nothing comes from outside during the run. `situation` is
what everybody knows, and `facts` are what only some people know. People are named by slot, because
the cast changes from one village to another: `guard`, `farmer`, `tavern_keeper`, `baker`,
`apprentice`, `villager_1` to `villager_3`. In texts, `{guard}` becomes the guard's name. Use absolute
dates ("the evening of day 2"): these texts are still read days later.

```yaml
situation: "Smugglers have been using the road at night for weeks."
facts:
  - text: "{guard} takes silver from smugglers to look away at night."
    known_by: [tavern_keeper]
```

## Output

Each run creates `runs/<timestamp>_<scenario>_<model>_<seed>/`:

| File | Content |
|---|---|
| `config.json` | the resolved configuration |
| `run.json` | models, URLs, options and limits (never API keys) |
| `events.jsonl` | everything that happened, one event per line (for the viewer) |
| `calls.jsonl` | every LLM call with its context, prompt and output (for the dataset) |
| `snapshots/` | the full world state every few ticks, and the affinity matrix every night |
| `summary.json` | the metrics of the run |
| `interviews/` | answers of the NPCs to our questions, if we asked any |

`action` and `utterance` events carry the `call_id` of the call that produced them.

In `action` events, `illegal` means the model chose something impossible in the state it saw.
`conflict` means it was possible, but another NPC acted first.

## Interviews

```
python -m village.interview runs/<run folder>
```

Asks the questions of `config/interviews/default.yaml` (or `--questions`) to every NPC, at the start and
at the end of a finished run, with the model that spoke for them. Read the answers in
`runs/<run folder>/interviews/default/report.md`. That is 140 calls with the default questions. The
limits given to the run apply again, from zero; `--max-cost-usd` and the others override them.

## Scripts

```
# Rebuild the dataset in another prompt style, from the logs alone.
# Runs of test villages are refused, unless you pass --allow-test.
python scripts/rerender.py runs/* --style short --out data/short.jsonl

# How much do several runs of one scenario in one village diverge?
python scripts/compare_runs.py runs/*_baseline_*
```

```
# Visual documentation: export all diagrams and rebuild docs/engine_overview.html.
# Needs Node and a Chrome (npx puppeteer browsers install chrome-headless-shell).
python scripts/make_diagrams.py

# Replace its examples by those of another run
python scripts/make_showcase.py runs/<run folder>
```
