# Behaviour and hardware

The [interviews](README.md) ask villagers what they think. These two checks look at what they
did, and at what it takes to run them. No model is called.

## Behaviour: 81 runs

`python scripts/behaviour_summary.py` reads the logs of the archived runs: 36 of the missing
coin story (two villages, two seeds) and 45 edge cases (five events, one seed). Nine
configurations each: four students, base and fine-tuned (V1), and the teacher.
All columns are in [results/behaviour.csv](results/behaviour.csv).

| Model | Hours lost, missing coin | Hours lost, edge cases | Conversations per run, missing coin | Conversations per run, edge cases |
| --- | ---: | ---: | ---: | ---: |
| 0.8B-base | 54% | 59% | 26.0 | 4.8 |
| 0.8B-v1 | 8% | 7% | 135.0 | 122.8 |
| 2B-base | 83% | 84% | 9.2 | 10.6 |
| 2B-v1 | 6% | 5% | 136.5 | 125.6 |
| 4B-base | 65% | 62% | 0.2 | 0.0 |
| 4B-v1 | 3% | 4% | 97.0 | 97.6 |
| 9B-base | 40% | 41% | 28.2 | 25.0 |
| 9B-v1 | 3% | 4% | 106.5 | 115.2 |
| Teacher | 5% | 9% | 95.5 | 110.4 |

An hour is lost when the model asks for something the engine cannot do: the villager rests
instead. Shares are pooled over the runs of a model.

- Every fine-tuned student loses 3 to 8% of its waking hours, like the teacher (5 to 9%). The base
  models lose 40 to 84%.
- For the 4B base model, 1,680 of 1,892 refused decisions on the missing coin name an unknown
  target: a person's name or a place, where the prompt asks for an identifier. The training
  taught the interface of the game. A more tolerant parser would help the base models; we did not
  measure by how much.
- `python scripts/plot_deliverables.py` (needs matplotlib) details these runs:
  [what refused decisions named](results/refusals.csv), [the five edge cases for the 4B and the
  teacher](results/edge_events.csv) and [lines repeated within a conversation](results/repetition.csv).
  It also draws the figures of the report.
- More conversations are not always better: the 0.8B and 2B talk more than the teacher, and
  score lower in the interviews.

## Hardware: GPU memory in 4-bit

`python scripts/estimate_vram.py` calculates `weights + cache + overhead` for a Q4_K_M file and
8,192 tokens of context. The longest call of the students' 72 test runs, prompt and
answer, takes 7,231 tokens.

| Student | Weights | Cache | Total |
| --- | ---: | ---: | ---: |
| Qwen3.5-0.8B | 0.496 GiB | 0.11 GiB | 1.1 to 1.4 GiB |
| Qwen3.5-2B | 1.193 GiB | 0.11 GiB | 1.8 to 2.1 GiB |
| Qwen3.5-4B | 2.553 GiB | 0.3 GiB | 3.3 to 3.6 GiB |
| Qwen3.5-9B | 5.29 GiB | 0.3 GiB | 6.1 to 6.4 GiB |

- The weights are the size of the GGUF file. LoRA is merged into them and adds nothing.
- One layer in four of Qwen3.5 is full attention, the only kind whose cache grows with the context.
- The overhead (0.5 to 0.8 GiB) is an assumption. `scripts/measure_vram.py` measures the total and
  the speed on an NVIDIA card. It has been tested with a fake server only, not yet on a card.

The memory hardly depends on the card, so a small card such as a GTX 1650 (4 GB) is enough to
check it. The speed does: it has to be measured on the card one wants to talk about.

The interview scores come from the full-precision models. Quality in 4-bit is not measured.
