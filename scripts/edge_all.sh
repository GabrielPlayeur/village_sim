#!/usr/bin/env bash
# Run the edge-case events on every model, one after the other: the teacher, then each
# student trained (models/<student>-v1/merged) and base. Serves each model with vLLM, runs
# scripts/edge_runs.sh, stops the server. Runs land in runs/eval/edge/<name>/.
#
#   nohup bash scripts/edge_all.sh > runs/logs/edge_all.log 2>&1 &
#   DAYS=3 MODELS="teacher Qwen3.5-9B-v1" bash scripts/edge_all.sh     # shorter, fewer models
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p runs/logs

STUDENTS="Qwen3.5-0.8B Qwen3.5-2B Qwen3.5-4B Qwen3.5-9B"
DEFAULT="teacher"
for s in $STUDENTS; do DEFAULT="$DEFAULT $s-v1 $s-base"; done
MODELS="${MODELS:-$DEFAULT}"

stop_server() {
  pkill -f "vllm serve" 2> /dev/null || true
  for _ in $(seq 60); do pgrep -f "vllm serve" > /dev/null || return 0; sleep 2; done
  pkill -9 -f "vllm serve" 2> /dev/null || true
  sleep 5
}
trap stop_server EXIT

for name in $MODELS; do
  case $name in  # served name, weights, prompt style: as in scripts/weekend.sh
    teacher) served=qwen3.6-35b-a3b; weights=Qwen/Qwen3.6-35B-A3B-FP8; style=full ;;
    *-v1) served=$name; weights="models/$name/merged"; style=short ;;
    *-base) served=$name; weights="Qwen/${name%-base}"; style=short ;;
  esac
  stop_server
  echo "$(date '+%H:%M') serving $served"
  ( source ~/vllm-env/bin/activate && MODEL="$weights" NAME="$served" exec bash scripts/serve_teacher.sh ) \
    > "runs/logs/vllm_edge_$served.log" 2>&1 &
  for _ in $(seq 180); do curl -sf localhost:8000/v1/models > /dev/null && break; sleep 10; done
  if ! curl -sf localhost:8000/v1/models > /dev/null; then
    echo "FAILED to serve $served (see runs/logs/vllm_edge_$served.log)"; continue
  fi
  NAME="$served" STYLE="$style" bash scripts/edge_runs.sh
done
echo "$(date '+%H:%M') done"
