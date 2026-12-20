"""How much GPU memory does a quantized student need? A calculation, no GPU needed.

    python scripts/estimate_vram.py                  # writes evaluation/results/vram_estimate.csv
    python scripts/estimate_vram.py --context 4096

memory = weights + cache + overhead

- weights: the size of the Q4_K_M GGUF file (text only, without the vision part). LoRA is
  merged into the weights, so a fine-tuned student weighs as much as its base model.
- cache: Qwen3.5 mixes two kinds of layers. One layer in four is full attention and keeps
  2 (key, value) x heads x 256 x context x 2 bytes (16 bits). The others are linear
  attention: their state has a fixed size, whatever the length of the prompt.
- overhead: CUDA and the working buffers of llama.cpp. It cannot be derived from the model,
  so it is an assumption, given as a range: OVERHEAD_GIB. scripts/measure_vram.py gives
  the real figure on a card.
"""

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path

GIB = 2**30
OVERHEAD_GIB = (0.5, 0.8)
HEAD_DIM = 256
LINEAR_DIM = 128  # of the keys and of the values in the linear attention layers


@dataclass(frozen=True)
class Student:
    """From config.json of Qwen/<name>, and the file size in unsloth/<name>-GGUF."""

    name: str
    weights_gib: float
    full_layers: int
    kv_heads: int
    linear_layers: int
    linear_heads: int


STUDENTS = (
    Student("Qwen3.5-0.8B", 0.496, 6, 2, 18, 16),
    Student("Qwen3.5-2B", 1.193, 6, 2, 18, 16),
    Student("Qwen3.5-4B", 2.553, 8, 4, 24, 32),
    Student("Qwen3.5-9B", 5.290, 8, 4, 24, 32),
)


def cache_gib(student: Student, context: int) -> float:
    """Key-value cache of the full attention layers, and state of the linear ones."""
    full = student.full_layers * 2 * student.kv_heads * HEAD_DIM * context * 2
    linear = student.linear_layers * student.linear_heads * LINEAR_DIM**2 * 4
    return (full + linear) / GIB


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--context", type=int, default=8192, help="tokens")
    parser.add_argument(
        "--out", type=Path, default=Path("evaluation/results/vram_estimate.csv")
    )
    args = parser.parse_args(argv)
    rows = []
    for student in STUDENTS:
        cache = cache_gib(student, args.context)
        known = student.weights_gib + cache
        rows.append(
            {
                "model": student.name,
                "quantization": "Q4_K_M",
                "context": args.context,
                "weights_gib": student.weights_gib,
                "cache_gib": round(cache, 2),
                "total_low_gib": round(known + OVERHEAD_GIB[0], 1),
                "total_high_gib": round(known + OVERHEAD_GIB[1], 1),
            }
        )
    with args.out.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(args.out.read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()
