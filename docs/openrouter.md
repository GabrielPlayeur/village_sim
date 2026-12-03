# Running with OpenRouter (DeepSeek V4.1 Flash 1017)

The teacher can be called through OpenRouter instead of our own server. `--backend openrouter`
sets everything:

| Setting | Value | Why |
|---|---|---|
| URL | `https://openrouter.ai/api/v1` | OpenAI-compatible |
| Model | `deepseek/deepseek-v4.1-flash-1017` | the dated snapshot, never an alias |
| Provider | `deepinfra/fp8`, no fallback, `require_parameters` | one provider, FP8 (not FP4), all our parameters supported; DeepSeek itself does not serve this snapshot |
| Reasoning | `reasoning: {effort: "none"}` | reasoning tokens are billed as output |
| Output | `response_format` with our JSON Schemas, `strict` | DeepInfra supports structured outputs |
| Cost limit | `--max-cost-usd` without prices | OpenRouter bills each call; the budget adds up what it reports |

`--model` and `--openrouter-provider` change the model or the provider; `--extra-body` overrides
any field of the preset. Every call of `calls.jsonl` records the model, the `provider` that served
it, prompt, cached, completion and `reasoning_tokens` (must stay 0), and `cost_usd`.
`summary.json` has the total under `usage.cost_usd`.

Prices listed by DeepInfra for this model: $0.098 per million input tokens, $0.294 output,
$0.0029 cached. Measured: about $0.00006 per decide or speak call, $0.0002 per reflect call,
and $0.05 to $0.06 per simulated day of 8 NPCs (with 4-line conversations; 8-line conversations
and invitations will cost more: check the first run).

## The key

The key is read from the environment only (`OPENROUTER_API_KEY`), never written anywhere.
It is set in `~/.profile`; a terminal that does not see it needs `source ~/.profile`.

```bash
echo ${OPENROUTER_API_KEY:+set}      # prints "set", never the key
```

## Commands

```bash
cd ~/village_sim && source .venv/bin/activate

# 0. Check the backend: raw call, one call per task, cache (about $0.001)
python scripts/check_model.py --backend openrouter --show

# 1. Smoke: one day of the smoke event (about $0.06, capped at $0.25)
python -m village.run --event config/events/smoke.yaml --backend openrouter --pilot \
    --days 1 --max-cost-usd 0.25

# 2. Pilot: 7 days of the rumor event (estimate $0.40 to $0.80, capped at $1.50)
python -m village.run --event config/events/rumor.yaml --backend openrouter --pilot \
    --days 7 --max-cost-usd 1.5
```

### Comparing behaviours (about $0.40)

Same cast with and without a starting situation, and the rumor event, two days each:

```bash
for E in config/events/smoke.yaml config/events/controls/quiet_smoke.yaml config/events/rumor.yaml; do
  python -m village.run --event $E --backend openrouter --pilot --days 2 --max-cost-usd 0.50
done
python scripts/behaviour_report.py $(ls -td runs/pilot/*/ | head -3)
python scripts/behaviour_report.py $(ls -td runs/pilot/*/ | head -3) --day 2
```

`behaviour_report` shows, per run, what NPCs asked for, how their hours went, how many
conversations repeated a pair of the same day, how many brought a starting fact to someone new,
the neglected duties and the memories written. `--day 2` shows whether the talk settles once the
news is old.

A progress bar shows the run (day, period, tick); under it, the time and cost so far and the estimated time and cost of the whole run. A run
that stops (limit, network) prints the command to resume it; resuming never pays twice for a call.

## Follow a run live, in a second terminal

```bash
sudo apt-get install -y jq          # once
R=$(ls -td runs/pilot/*/ | head -1)

# what people say
tail -f $R/events.jsonl | jq -r 'select(.type=="utterance")
  | "\(.tick) \(.actors[0]) \(if .payload.whisper then "whispers to" else "to" end) \(.actors[1]): \(.payload.text)"'

# every call: tokens, cache, reasoning, cost, provider
tail -f $R/calls.jsonl | jq -r '"\(.tick) \(.task) \(.npc): in \(.prompt_tokens) (cached \(.cached_tokens)) out \(.completion_tokens) reasoning \(.reasoning_tokens) $\(.cost_usd) \(.provider) valid=\(.valid)"'

# nightly reflections: new intentions
tail -f $R/events.jsonl | jq -r 'select(.type=="reflect") | "\(.actors[0]): \([.payload.intentions[].text] | join(" / "))"'
```

## After the run

```bash
R=$(ls -td runs/pilot/*_rumor_*/ | head -1)

jq '{status, llm_calls, token_usage, usage, facts, intentions, gatherings, whispers}' $R/summary.json

# transcript for a group reading: facts, every conversation, every nightly reflection
python scripts/timeline.py $R --reading > $R/transcript.txt

# interviews at the start and the end (9 questions, about 140 calls, about $0.01)
python -m village.interview $R
less $R/interviews/default/report.md

# showcase: real examples in docs/engine_overview.html (rewrites files under docs/)
python scripts/make_showcase.py $R
```
