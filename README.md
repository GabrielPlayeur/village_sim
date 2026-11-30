# Living Village: simulation engine

A headless village simulation where NPCs are driven by an LLM. Every run is fully logged,
so a separate viewer can replay it and the LLM calls can be reused for fine-tuning.
The project plan is in [docs/plan.md](docs/plan.md).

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

## Output

Each run creates `runs/<timestamp>_<scenario>_<model>_<seed>/`:

| File | Content |
|---|---|
| `config.json` | the resolved configuration |
| `events.jsonl` | everything that happened, one event per line (for the viewer) |
| `calls.jsonl` | every LLM call with its context, prompt and output (for the dataset) |
| `snapshots/` | the full world state every few ticks, and the affinity matrix every night |
| `summary.json` | the metrics of the run |

`action` and `utterance` events carry the `call_id` of the call that produced them.

In `action` events, `illegal` means the model chose something impossible in the state it saw.
`conflict` means it was possible, but another NPC acted first.
