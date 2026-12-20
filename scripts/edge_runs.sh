#!/usr/bin/env bash
# Run the edge-case events (config/events/edge/, split: test, never training data) against
# the model vLLM already serves on localhost:8000 (scripts/serve_teacher.sh, or MODEL/NAME
# set to a student). All events run in parallel; runs land in runs/eval/edge/<name>/.
#
#   NAME=qwen3.6-35b-a3b bash scripts/edge_runs.sh                 # the teacher, full prompts
#   NAME=Qwen3.5-9B-v1 STYLE=short bash scripts/edge_runs.sh       # a student, as in the eval
#   NAME=... DAYS=2 SEED=1 EVENTS="edge_ball edge_oracle" bash scripts/edge_runs.sh
set -uo pipefail
cd "$(dirname "$0")/.."
source .venv/bin/activate

NAME="${NAME:?the served model name, as in --served-model-name}"
STYLE="${STYLE:-full}"
SEED="${SEED:-1}"
EVENTS="${EVENTS:-$(ls config/events/edge/ | sed 's/\.yaml$//')}"
DIR="runs/eval/edge/$NAME"
mkdir -p "$DIR" runs/logs

export VILLAGE_BASE_URL=http://localhost:8000/v1 VILLAGE_MODEL="$NAME"
EXTRA='{"top_p": 0.8, "top_k": 20, "chat_template_kwargs": {"enable_thinking": false}}'

for event in $EVENTS; do
  python -m village.run --event "config/events/edge/$event.yaml" --seed "$SEED" --quiet \
    --backend openai --prompt-style "$STYLE" --runs-dir "$DIR" --extra-body "$EXTRA" \
    ${DAYS:+--days "$DAYS"} > "runs/logs/edge_${NAME}_${event}.log" 2>&1 \
    && echo "ok $event" || echo "FAILED $event (see runs/logs/edge_${NAME}_${event}.log)" &
done
wait
