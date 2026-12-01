# Living Village: simulation engine

A headless village simulation where NPCs are driven by an LLM. Every run is fully logged,
so a separate viewer can replay it and the LLM calls can be reused for fine-tuning.
The project plan is in [docs/plan.md](docs/plan.md), and the code is explained in
[docs/architecture.md](docs/architecture.md).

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
| `smoke.yaml` | 2 days, one god seed of each kind: checks that the engine works |
| `no_seed.yaml` | no god intervention: the emergence baseline |
| `rumor.yaml` | flagship: a rumor is whispered to the tavern keeper on day 1 |
| `inspire_party.yaml` | someone is inspired to throw a party |
| `conflict.yaml` | an event sets a villager and the baker against each other |
| `missing_coin.yaml` | held out for testing |

A scenario lists its interventions. `day` starts at 1 and `tick_of_day` at 0 (dawn). People are
named by slot, because the cast changes from one village to another: `guard`, `farmer`,
`tavern_keeper`, `baker`, `apprentice`, `villager_1` to `villager_3`. In texts, `{guard}` becomes
the guard's name.

```yaml
interventions:
  - {kind: whisper, day: 1, tick_of_day: 3, target: tavern_keeper, message: "{guard} ..."}
  - {kind: inspire, day: 1, tick_of_day: 2, target: baker, desire: "You want to ..."}
  - {kind: event, day: 1, tick_of_day: 4, location: farm, description: "...",
     witnesses: [farmer]}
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

`action` and `utterance` events carry the `call_id` of the call that produced them.

In `action` events, `illegal` means the model chose something impossible in the state it saw.
`conflict` means it was possible, but another NPC acted first.

## Scripts

```
# Rebuild the dataset in another prompt style, from the logs alone.
# Runs of test villages are refused, unless you pass --allow-test.
python scripts/rerender.py runs/* --style short --out data/short.jsonl

# How much do several runs of one scenario in one village diverge?
python scripts/compare_runs.py runs/*_no_seed_*
```
