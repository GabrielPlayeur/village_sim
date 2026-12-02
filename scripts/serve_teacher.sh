#!/usr/bin/env bash
# Serve the teacher model with vLLM on the project server (one NVIDIA L20, 46 GB).
#
#   pip install -U "vllm>=0.17"        # in its own environment, on the server
#   bash scripts/serve_teacher.sh       # downloads about 37 GB the first time
#
# Then, from this repository (on the server, or through: ssh -L 8000:localhost:8000 server):
#   python scripts/check_model.py --base-url http://localhost:8000/v1 --model qwen3.6-35b-a3b
#
# Why these flags:
# - FP8 weights (~35 GB) leave room for the KV cache; BF16 (~70 GB) would not fit.
# - Thinking is off for every request: the answers are short JSON, and reasoning would
#   multiply output tokens and latency. The reasoning parser stays, so that any reasoning
#   that slips through is put apart and flagged (thinking: true in calls.jsonl).
# - Prefix caching (on by default) reuses the fixed start of the prompts; prompt tokens
#   details make the server report how many prompt tokens came from the cache.
# - Our prompts are under 2,000 tokens and answers under 1,200: 8,192 is plenty, and a
#   short context leaves more memory for concurrent requests.
# - No images: the vision encoder gets no memory budget.
# - Listening on localhost only: the API has no key. Use an SSH tunnel from elsewhere.
set -euo pipefail

MODEL="${MODEL:-Qwen/Qwen3.6-35B-A3B-FP8}"
NAME="${NAME:-qwen3.6-35b-a3b}"
PORT="${PORT:-8000}"

exec vllm serve "$MODEL" \
  --served-model-name "$NAME" \
  --host 127.0.0.1 --port "$PORT" \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.92 \
  --max-num-seqs 64 \
  --reasoning-parser qwen3 \
  --default-chat-template-kwargs '{"enable_thinking": false}' \
  --enable-prefix-caching \
  --enable-prompt-tokens-details \
  --limit-mm-per-prompt '{"image": 0, "video": 0}' \
  --trust-remote-code
