#!/usr/bin/env bash
# Everything from the teacher runs to the evaluation of the students, unattended, on the server.
#
#   tmux new -s weekend
#   bash scripts/weekend.sh 2>&1 | tee -a runs/weekend.log
#   # Ctrl-b d to leave it; tmux attach -t weekend to come back
#
# Needs steps 2 to 4 of docs/server_guide.md done (mirrors, project venv, ~/vllm-env).
# Phases, in order; each one is skipped when its result is already there, so running the
# script again after a crash or a reboot goes on where it stopped:
#   1. download the teacher and the students (resumes cut downloads)
#   2. serve the teacher, check it (scripts/check_model.py); stop everything if it fails
#   3. teacher runs on the training events (EVENTS x SEEDS), PARALLEL at a time
#   4. the teacher plays the test events, and is interviewed: the reference
#   5. build the dataset (data/v1), then a random sample of TRAIN_EXAMPLES for training
#   6. for each student, smallest first: train, then the trained and the base model play
#      the test events and are interviewed
#   7. reports in runs/eval/reports/
# A failed step is written in runs/weekend.status and the script goes on with the next one.
# Times are guesses (no run on this server yet): about 5 h of teacher runs, 12 h of training
# with 6000 examples, 1 h of evaluation per model. The smallest students finish first.
set -uo pipefail
cd "$(dirname "$0")/.."

EVENTS="${EVENTS:-conflict_5 dragon_6 election_8 festival_2 party_3 potion_9 quiet_7 rumor_1 spy_10 treasure_4}"
SEEDS="${SEEDS:-1 2 3}"
TEST_EVENTS="${TEST_EVENTS:-missing_coin_101 missing_coin_102}"
TEST_SEEDS="${TEST_SEEDS:-1 2}"
PARALLEL="${PARALLEL:-4}"
TEACHER="${TEACHER:-Qwen/Qwen3.6-35B-A3B-FP8}"
TEACHER_NAME=qwen3.6-35b-a3b
STUDENTS="${STUDENTS:-Qwen3.5-0.8B Qwen3.5-2B Qwen3.5-4B Qwen3.5-9B}"  # under Qwen/
TRAIN_EXAMPLES="${TRAIN_EXAMPLES:-6000}"
BACKEND="${BACKEND:-openai}"  # mock: tries the run loop without a server

export VILLAGE_BASE_URL=http://localhost:8000/v1
# transformers fetches compiled kernels from huggingface.co itself, which the server cannot
# reach (the mirror is only used for models): use its plain PyTorch code instead.
export USE_HUB_KERNELS=0
export EXTRA='{"top_p": 0.8, "top_k": 20, "chat_template_kwargs": {"enable_thinking": false}}'
STATUS=runs/weekend.status
LOGS=runs/logs
mkdir -p "$LOGS" runs/eval/reports models data

note() { echo "$(date '+%a %H:%M') $*" | tee -a "$STATUS"; }

# --- the model server ---------------------------------------------------------------------

serve() {  # serve <model path or id> <name>: start vLLM and wait until it answers
  stop_server
  note "serving $2"
  ( source ~/vllm-env/bin/activate && MODEL="$1" NAME="$2" exec bash scripts/serve_teacher.sh ) \
    > "$LOGS/vllm_$2.log" 2>&1 &
  SERVER=$!
  export VILLAGE_MODEL="$2"
  for _ in $(seq 180); do  # up to 30 minutes: loading, compiling, CUDA graphs
    curl -sf localhost:8000/v1/models > /dev/null && return 0
    kill -0 "$SERVER" 2> /dev/null || break
    sleep 10
  done
  note "FAILED to serve $2 (see $LOGS/vllm_$2.log)"
  stop_server
  return 1
}

stop_server() {
  pkill -f "vllm serve" 2> /dev/null || true
  for _ in $(seq 60); do pgrep -f "vllm serve" > /dev/null || return 0; sleep 2; done
  pkill -9 -f "vllm serve" 2> /dev/null || true
  sleep 5
}
trap stop_server EXIT

# --- runs ---------------------------------------------------------------------------------

finished() { grep -q '"status": "finished"' "$1/summary.json" 2> /dev/null; }

run_one() {  # run_one <runs dir> <event> <seed> <prompt style>: start, or resume once
  local dir=$1 event=$2 seed=$3 style=$4 last
  last=$(ls -d "$dir"/*_"${event}_${VILLAGE_MODEL}_${seed}" 2> /dev/null | tail -1)
  if [ -n "$last" ] && finished "$last"; then return 0; fi
  local log="$LOGS/$(basename "$dir")_${event}_${seed}.log"
  if [ -n "$last" ]; then
    python -m village.run --resume "$last" --quiet >> "$log" 2>&1
  else
    python -m village.run --event "config/events/$event.yaml" --seed "$seed" --quiet \
      --backend "$BACKEND" --prompt-style "$style" --runs-dir "$dir" --extra-body "$EXTRA" \
      > "$log" 2>&1
  fi
  last=$(ls -d "$dir"/*_"${event}_${VILLAGE_MODEL}_${seed}" 2> /dev/null | tail -1)
  if [ -n "$last" ] && ! finished "$last"; then  # stopped by the network: one more try
    python -m village.run --resume "$last" --quiet >> "$log" 2>&1
  fi
  if [ -n "$last" ] && finished "$last"; then echo "ok $event $seed"
  else note "FAILED run $event seed $seed in $dir (see $log)"; fi
}
export -f run_one finished note
export BACKEND STATUS LOGS

play() {  # play <runs dir> <prompt style> <events> <seeds>: all pairs, PARALLEL at a time
  for s in $4; do for e in $3; do echo "$1 $e $s $2"; done; done |
    xargs -P "$PARALLEL" -L 1 bash -c 'run_one "$0" "$1" "$2" "$3"'
}

interview_all() {  # interview_all <runs dir>: the model being served answers for its runs
  for run in "$1"/*_"${VILLAGE_MODEL}"_*/; do
    [ -f "$run/interviews/default/summary.json" ] && continue
    finished "$run" || continue
    python -m village.interview "$run" >> "$LOGS/interviews.log" 2>&1 \
      || note "FAILED interview $run"
  done
}

# --- phases -------------------------------------------------------------------------------

download() {
  note "phase 1: downloads"
  source ~/vllm-env/bin/activate
  for model in "$TEACHER" $(for s in $STUDENTS; do echo "Qwen/$s"; done); do
    for _ in 1 2 3; do hf download "$model" > /dev/null && break; sleep 60; done \
      || note "FAILED download $model"
  done
  deactivate
}

teacher() {
  note "phase 2: teacher"
  if [ "$BACKEND" != mock ]; then
    serve "$TEACHER" "$TEACHER_NAME" || exit 1
    python scripts/check_model.py --extra-body "$EXTRA" > "$LOGS/check_model.log" 2>&1 \
      || { note "FAILED check_model: nothing else can run (see $LOGS/check_model.log)"; exit 1; }
  else
    export VILLAGE_MODEL=mock
  fi
  note "phase 3: teacher runs"
  play runs "full" "$EVENTS" "$SEEDS"
  note "phase 4: teacher on the test events"
  play runs/eval/teacher "full" "$TEST_EVENTS" "$TEST_SEEDS"
  [ "$BACKEND" != mock ] && interview_all runs/eval/teacher
  stop_server
}

dataset() {
  note "phase 5: dataset"
  local runs=()
  for run in runs/2026*/; do finished "$run" && runs+=("$run"); done
  if [ ! -f data/v1/stats.json ]; then
    python scripts/build_dataset.py "${runs[@]}" --out data/v1 > "$LOGS/dataset.log" 2>&1 \
      || { note "FAILED build_dataset (see $LOGS/dataset.log)"; exit 1; }
  fi
  # build_dataset writes runs one after the other: a random sample keeps every village
  mkdir -p data/v1-sample
  shuf -n "$TRAIN_EXAMPLES" --random-source=<(yes) data/v1/train.jsonl > data/v1-sample/train.jsonl
  shuf -n $((TRAIN_EXAMPLES / 10)) --random-source=<(yes) data/v1/val.jsonl > data/v1-sample/val.jsonl
  note "dataset: ${#runs[@]} runs, $(wc -l < data/v1/train.jsonl) train examples, sample of $(wc -l < data/v1-sample/train.jsonl)"
}

students() {
  uv pip install -q -e ".[train]" >> "$LOGS/train_install.log" 2>&1 \
    || { note "FAILED install of .[train]"; return; }
  # Triton kernels for the linear attention layers of Qwen3.5, from the PyPI mirror; without
  # them transformers falls back on plain PyTorch, several times slower.
  uv pip install -q flash-linear-attention >> "$LOGS/train_install.log" 2>&1 \
    || note "WARNING flash-linear-attention not installed: training will be slower"
  for student in $STUDENTS; do
    local out="models/$student-v1"
    note "phase 6: $student"
    if [ ! -f "$out/merged/config.json" ]; then
      local batch=(--batch-size 4 --grad-accum 4)
      [[ $student == *9B* ]] && batch=(--batch-size 1 --grad-accum 16)
      python scripts/train_student.py --model "Qwen/$student" --data data/v1-sample \
        --out "$out" --merge "${batch[@]}" > "$out.log" 2>&1 \
        || note "FAILED training $student (see $out.log)"
    fi
    if [ -f "$out/merged/config.json" ] && serve "$out/merged" "$student-v1"; then
      play "runs/eval/$student-v1" short "$TEST_EVENTS" "$TEST_SEEDS"
      interview_all "runs/eval/$student-v1"
    fi
    if serve "Qwen/$student" "$student-base"; then
      play "runs/eval/$student-base" short "$TEST_EVENTS" "$TEST_SEEDS"
      interview_all "runs/eval/$student-base"
    fi
    stop_server
  done
}

reports() {
  note "phase 7: reports"
  for event in $TEST_EVENTS; do
    local runs=()
    for run in runs/eval/*/*_"$event"_*/; do finished "$run" && runs+=("$run"); done
    [ ${#runs[@]} -eq 0 ] && continue
    python scripts/behaviour_report.py "${runs[@]}" > "runs/eval/reports/behaviour_$event.txt" 2>&1
    python scripts/compare_runs.py "${runs[@]}" > "runs/eval/reports/divergence_$event.txt" 2>&1
  done
  cp data/v1/stats.json runs/eval/reports/dataset_stats.json 2> /dev/null
  for student in $STUDENTS; do
    cp "models/$student-v1/loss.json" "runs/eval/reports/loss_$student.json" 2> /dev/null
  done
}

source .venv/bin/activate
note "start"
[ "$BACKEND" != mock ] && download
teacher
dataset
[ "$BACKEND" != mock ] && students
reports
note "done"
