"""Does a student fit on a gamer's PC? Measure the GPU memory and the speed of GGUF models.

Needs an NVIDIA card and llama-server (a CUDA build of llama.cpp), not vLLM:
    python scripts/measure_vram.py --server path/to/llama-server \
        --run runs/eval/Qwen3.5-4B-v1/<run folder> models/*.gguf

For each model: start llama-server with every layer on the GPU, replay real calls taken from
the logs of a run (same prompts, same number of output tokens), and read the memory with
nvidia-smi before loading and while answering. The time of one village day is the mean time
of each kind of call times the number of such calls per day in the run. Quality is not
measured here. LoRA does not change the size: a merged student weighs as much as its base.
"""

import argparse
import csv
import json
import subprocess
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

URL = "http://127.0.0.1:{port}{path}"
SAMPLE = {"decide": 12, "speak": 10, "summarize": 4, "reflect": 4}
MIB = 2**20


def gpu_memory() -> int:
    """Memory in use on the first GPU, in MiB."""
    query = ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]
    answer = subprocess.run(query, capture_output=True, text=True, check=True)
    return int(answer.stdout.split()[0])


def load_calls(run: Path) -> tuple[dict[str, list[dict[str, Any]]], dict[str, float]]:
    """Calls to replay, spread over the run, and the number of calls per day, by task."""
    by_task = defaultdict(list)
    with (run / "calls.jsonl").open(encoding="utf-8") as lines:
        for line in lines:
            call = json.loads(line)
            by_task[call["task"]].append(call)
    days = json.loads((run / "summary.json").read_text())["ticks_run"] / 24
    sample = {}
    for task, count in SAMPLE.items():
        calls = by_task[task]
        sample[task] = calls[:: max(1, len(calls) // count)][:count]
        # the longest prompt too, so that the memory is the worst case of the run
        sample[task].append(max(calls, key=lambda c: c["prompt_tokens"]))
    return sample, {task: len(by_task[task]) / days for task in SAMPLE}


def ask(port: int, call: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    """Replay one call. Returns its duration and the timings of the server."""
    body = {
        "messages": call["messages"],
        "max_tokens": call["completion_tokens"],
        "ignore_eos": True,
        "temperature": call["temperature"],
        "top_p": 0.8,
        "top_k": 20,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    request = urllib.request.Request(
        URL.format(port=port, path="/v1/chat/completions"),
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=900) as reply:
        answer = json.load(reply)
    return time.perf_counter() - start, answer["timings"]


def wait_until_ready(server: subprocess.Popen, port: int) -> bool:
    """True when the model answers, False when the server died (usually out of memory)."""
    while server.poll() is None:
        try:
            urllib.request.urlopen(URL.format(port=port, path="/health"), timeout=2)
            return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.5)
    return False


def measure(model: Path, args: argparse.Namespace) -> dict[str, Any]:
    """One row of the table."""
    sample, per_day = load_calls(args.run)
    row: dict[str, Any] = {
        "model": model.stem,
        "file_mib": round(model.stat().st_size / MIB),
        "context": args.context,
        "gpu_layers": args.gpu_layers,
    }
    before = gpu_memory()
    command = [args.server, "-m", model, "-c", args.context, "-np", 1]
    command += ["-ngl", args.gpu_layers, "--fit", "off", "--port", args.port]
    log = args.logs / f"{model.stem}.log"
    with log.open("w") as output:
        server = subprocess.Popen(
            [str(part) for part in command], stdout=output, stderr=subprocess.STDOUT
        )
        try:
            if not wait_until_ready(server, args.port):
                return row | {"result": f"does not load (see {log.name})"}
            loaded = peak = gpu_memory() - before
            seconds, prompt, output_tokens = {}, [0, 0.0], [0, 0.0]
            for task, calls in sample.items():
                times = []
                for call in calls:
                    duration, timings = ask(args.port, call)
                    peak = max(peak, gpu_memory() - before)
                    times.append(duration)
                    prompt[0] += timings["prompt_n"]
                    prompt[1] += timings["prompt_ms"] / 1000
                    output_tokens[0] += timings["predicted_n"]
                    output_tokens[1] += timings["predicted_ms"] / 1000
                # the longest prompt was added for the memory, not for the mean time
                seconds[task] = sum(times[:-1]) / len(times[:-1])
        except (urllib.error.URLError, OSError) as error:
            return row | {"result": f"stopped: {error}"}
        finally:
            server.terminate()
            server.wait()
            time.sleep(3)  # the driver gives the memory back
    day = sum(seconds[task] * per_day[task] for task in seconds)
    return row | {
        "result": "ok",
        "vram_loaded_mib": loaded,
        "vram_peak_mib": peak,
        "prompt_tokens_per_s": round(prompt[0] / prompt[1]),
        "output_tokens_per_s": round(output_tokens[0] / output_tokens[1], 1),
        **{f"{task}_s": round(value, 2) for task, value in seconds.items()},
        "village_day_min": round(day / 60, 1),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", type=Path, nargs="+", help="GGUF files")
    parser.add_argument("--server", type=Path, required=True, help="llama-server")
    parser.add_argument("--run", type=Path, required=True, help="run to replay")
    parser.add_argument("--context", type=int, default=8192)
    parser.add_argument("--gpu-layers", type=int, default=99, help="99: all of them")
    parser.add_argument("--port", type=int, default=8099)
    parser.add_argument("--logs", type=Path, default=Path("runs/logs"))
    parser.add_argument("--out", type=Path, default=Path("evaluation/results/vram.csv"))
    args = parser.parse_args(argv)
    args.logs.mkdir(parents=True, exist_ok=True)
    rows = []
    for model in args.models:
        rows.append(measure(model, args))
        print(json.dumps(rows[-1]), flush=True)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with args.out.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Written to {args.out}")


if __name__ == "__main__":
    main()
