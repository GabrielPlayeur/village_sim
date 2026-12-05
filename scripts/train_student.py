"""Fine-tune a student model on the dataset with LoRA: the prompt is masked in the loss.

Example (on the server):
    pip install -e ".[train]"
    python scripts/train_student.py --model Qwen/Qwen3-1.7B --data data/v1 \
        --out models/qwen3-1.7b-v1

Dry run on any machine, a few steps on a tiny model:
    python scripts/train_student.py --model HuggingFaceTB/SmolLM2-135M-Instruct \
        --data data/v1 --out /tmp/dry --max-steps 3 --limit 16 --max-length 1536

Reads train.jsonl and val.jsonl of scripts/build_dataset.py. Each example is rendered with
the student's own chat template; only the tokens of the answer (the last message) count in
the loss, so the student learns to answer, not to repeat prompts. Examples longer than
--max-length are dropped, never cut: a cut answer would teach broken JSON.

Writes in --out: the LoRA adapter and the tokenizer (vLLM can serve the adapter as is, or
use --merge for a full model), loss.json (training and validation loss per step) and
lengths.json (token lengths per task, measured with the real tokenizer).
"""

import argparse
import json
from pathlib import Path
from typing import Any

import torch
from peft import LoraConfig, get_peft_model
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    DataCollatorForSeq2Seq,
    Trainer,
    TrainingArguments,
)

IGNORE = -100  # label of the tokens that do not count in the loss
TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def load(path: Path, limit: int | None) -> list[dict[str, Any]]:
    """The examples of one file, or the first `limit` of them."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines[:limit]]


def encode(example: dict[str, Any], tokenizer: Any) -> dict[str, list[int]]:
    """Token ids of the whole conversation, and labels that only keep the answer."""
    *prompt, answer = example["messages"]
    assert answer["role"] == "assistant"
    # Templates differ between models; rendering the prompt with the generation prompt,
    # then the whole conversation, gives the exact split point for any of them.
    # Thinking off, as when the student is served: Qwen3.5-4B/9B open a <think> in the
    # generation prompt otherwise, and the split no longer falls on a token boundary.
    # Templates without thinking ignore the flag.
    head = _ids(
        tokenizer.apply_chat_template(
            prompt, add_generation_prompt=True, enable_thinking=False
        )
    )
    full = _ids(
        tokenizer.apply_chat_template(example["messages"], enable_thinking=False)
    )
    if full[: len(head)] != head:
        raise ValueError(f"{example['call_id']}: the template changes the prompt")
    if tokenizer.eos_token_id is not None and full[-1] != tokenizer.eos_token_id:
        full = [*full, tokenizer.eos_token_id]  # the student must learn to stop
    labels = [IGNORE] * len(head) + full[len(head) :]
    return {"input_ids": full, "attention_mask": [1] * len(full), "labels": labels}


def _ids(rendered: Any) -> list[int]:
    """Token ids, whether the tokenizer returns a list or a dict of them."""
    return list(rendered["input_ids"] if hasattr(rendered, "keys") else rendered)


def encode_all(
    examples: list[dict[str, Any]], tokenizer: Any, max_length: int
) -> tuple[list[dict[str, list[int]]], dict[str, Any]]:
    """Encoded examples that fit, and their lengths per task."""
    kept, lengths, dropped = [], {}, {}
    for example in examples:
        encoded = encode(example, tokenizer)
        size = len(encoded["input_ids"])
        lengths.setdefault(example["task"], []).append(size)
        if size > max_length:
            dropped[example["task"]] = dropped.get(example["task"], 0) + 1
            continue
        kept.append(encoded)
    report = {
        task: {"examples": len(s), "mean": round(sum(s) / len(s)), "max": max(s)}
        for task, s in lengths.items()
    }
    return kept, {"per_task": report, "too_long": dropped}


def _warmup(examples: int, args: argparse.Namespace) -> int:
    """3% of the optimizer steps, at least one."""
    per_step = args.batch_size * args.grad_accum
    steps = (
        args.max_steps if args.max_steps > 0 else -(-examples // per_step) * args.epochs
    )
    return max(1, int(0.03 * steps))


def main(argv: list[str] | None = None) -> None:
    """Train one student."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True, help="Hugging Face id or local path")
    parser.add_argument("--data", type=Path, required=True, help="build_dataset output")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=float, default=2)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--max-length", type=int, default=4096)
    # One example at a time: the logits of a long example over Qwen3.5's 248k-token vocabulary
    # take ~4 GB in float32, so a batch of 4 ran out of the L20's 46 GB at any size.
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=16)
    parser.add_argument("--max-steps", type=int, default=-1, help="for a dry run")
    parser.add_argument("--limit", type=int, help="first examples only, for a dry run")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--merge", action="store_true", help="also save a full model")
    args = parser.parse_args(argv)

    tokenizer = AutoTokenizer.from_pretrained(args.model)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    train, lengths = encode_all(
        load(args.data / "train.jsonl", args.limit), tokenizer, args.max_length
    )
    val, _ = encode_all(
        load(args.data / "val.jsonl", args.limit), tokenizer, args.max_length
    )
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "lengths.json").write_text(json.dumps(lengths, indent=2))
    print(f"{len(train)} training and {len(val)} validation examples; {lengths}")

    bf16 = torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    model = AutoModelForCausalLM.from_pretrained(
        args.model, dtype=torch.bfloat16 if bf16 else torch.float32
    )
    targets = [
        t for t in TARGETS if any(n.endswith(t) for n, _ in model.named_modules())
    ]
    lora = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=0.05,
        target_modules=targets,
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()
    trainer = Trainer(
        model=model,
        args=TrainingArguments(
            output_dir=str(args.out / "checkpoints"),
            num_train_epochs=args.epochs,
            max_steps=args.max_steps,
            learning_rate=args.lr,
            lr_scheduler_type="cosine",
            warmup_steps=_warmup(len(train), args),
            per_device_train_batch_size=args.batch_size,
            per_device_eval_batch_size=args.batch_size,
            gradient_accumulation_steps=args.grad_accum,
            gradient_checkpointing=torch.cuda.is_available(),
            bf16=bf16,
            logging_steps=1 if args.max_steps > 0 else 10,
            eval_strategy="epoch" if val and args.max_steps < 0 else "no",
            save_strategy="epoch" if args.max_steps < 0 else "no",
            save_total_limit=1,
            report_to="none",
            seed=args.seed,
        ),
        train_dataset=train,
        eval_dataset=val or None,
        # Pads the labels with IGNORE too, so padding never counts in the loss.
        data_collator=DataCollatorForSeq2Seq(tokenizer, label_pad_token_id=IGNORE),
    )
    trainer.train()
    if val:
        print(trainer.evaluate())
    history = trainer.state.log_history
    (args.out / "loss.json").write_text(json.dumps(history, indent=2))
    model.save_pretrained(args.out / "adapter")
    tokenizer.save_pretrained(args.out / "adapter")
    if args.merge:
        merged = model.merge_and_unload()
        merged.save_pretrained(args.out / "merged")
        tokenizer.save_pretrained(args.out / "merged")
    print(f"Saved to {args.out}")


if __name__ == "__main__":
    main()
