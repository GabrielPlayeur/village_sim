"""Check a model before any real run: reasoning, output length, cache, usage and cost.

Examples:
  python scripts/check_model.py --backend openrouter            # DeepSeek V4.1 Flash 1017
  python scripts/check_model.py --base-url http://localhost:8000/v1 --model qwen3.6-35b-a3b

Steps (a few hundredths of a cent with OpenRouter):
1. one raw call with a tiny prompt that must answer {"msg": "..."};
2. one call per task of the engine (decide, speak, reflect, summarize, interview), built by the engine
   from the first NPCs of an event at tick 0, shown in full with --show;
3. the same calls again: the second round should read most of its prompt from the cache.
It fails if an answer contains reasoning, is not valid for its schema, is too long, or if
the backend does not report its usage and the exact model. Nothing is written to runs/.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from statistics import mean
from typing import get_args

from village.agents.contexts import (
    decide_context,
    interview_context,
    reflect_context,
    speak_context,
    summarize_context,
)
from village.agents.prompts import render
from village.config import load_config
from village.llm.build import add_model_options, api_key, build_client
from village.llm.client import LLMClient, LLMRequest, LLMResponse
from village.llm.parsing import parse_output
from village.models.activity import Trigger
from village.models.contexts import SaidLine
from village.models.llm_io import output_schema
from village.models.options import (
    OPENROUTER_MODEL,
    OPENROUTER_PROVIDER,
    Backend,
    BudgetLimits,
    ModelChoice,
    RunOptions,
    openrouter_body,
)
from village.models.records import Message
from village.world.state import initial_state

ROOT = Path(__file__).parent.parent
MAX_TOKENS = {
    "decide": 200,
    "speak": 150,
    "reflect": 1200,
    "summarize": 120,
    "interview": 300,
}
QUESTION = "What do you think of the people of this village?"
RAW_ID = "check-raw"
RAW_SCHEMA = {
    "type": "object",
    "properties": {"msg": {"type": "string"}},
    "required": ["msg"],
    "additionalProperties": False,
}


def requests(event: Path, npcs: int = 8) -> list[LLMRequest]:
    """One call per task for each of the first NPCs, as the engine builds them."""
    config = load_config(event, allow_draft=True)
    settings = config.scenario.settings
    state = initial_state(config)
    people = list(state.npcs.values())
    free = [Trigger(type="activity_ended", detail="You are free now.")]
    result = []
    for index, npc in enumerate(people[:npcs]):
        partner = people[(index + 1) % len(people)]
        contexts = {
            "decide": decide_context(state, settings, npc, free),
            "speak": speak_context(state, settings, npc, partner, [], 4, "the news"),
            "reflect": reflect_context(state, settings, npc),
            "summarize": summarize_context(
                state,
                f"check_{npc.id}",
                npc,
                partner,
                "the news",
                [
                    SaidLine(speaker=npc.name, text="Have you heard about the mill?"),
                    SaidLine(speaker=partner.name, text="No. What about it?"),
                    SaidLine(
                        speaker=npc.name,
                        text="The miller sold it, but keep it to yourself.",
                        whisper=True,
                    ),
                ],
            ),
            "interview": interview_context(state, settings, npc, QUESTION, ""),
        }
        for task, context in contexts.items():
            limit = (
                settings.reflect_max_tokens
                if task == "reflect"
                else settings.max_tokens
            )
            result.append(
                LLMRequest(
                    call_id=f"check-{task}-{npc.id}",
                    task=task,
                    npc=npc.id,
                    tick=0,
                    prompt_style=settings.prompt_style,
                    context=context,
                    messages=render(task, context, settings.prompt_style),
                    json_schema=output_schema(task),
                    temperature=settings.temperature,
                    max_tokens=limit,
                    seed=0,
                )
            )
    return result


def raw_request(sample: LLMRequest) -> LLMRequest:
    """The smallest call: is the backend there, and does it reason?"""
    return sample.model_copy(
        update={
            "call_id": RAW_ID,
            "messages": [
                Message(role="system", content='Answer with JSON only: {"msg": "..."}'),
                Message(role="user", content="Say hello in three words."),
            ],
            "json_schema": RAW_SCHEMA,
            "max_tokens": 30,
        }
    )


def _is_msg(text: str) -> bool:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return False
    return isinstance(data, dict) and isinstance(data.get("msg"), str)


def problems(batch: list[LLMRequest], answers: list[LLMResponse]) -> list[str]:
    """What is wrong with one round of answers."""
    found = []
    for request, answer in zip(batch, answers):
        label = request.call_id
        if answer.error:
            found.append(f"{label}: {answer.error}")
            continue
        if answer.thinking or answer.reasoning_tokens:
            found.append(f"{label}: reasoning ({answer.reasoning_tokens} tokens)")
        if request.call_id == RAW_ID:
            if not _is_msg(answer.text):
                found.append(f"{label}: not {{'msg': ...}}: {answer.text[:200]!r}")
        else:
            _, error = parse_output(request.task, answer.text)
            if error:
                found.append(f"{label}: {error}: {answer.text[:200]!r}")
        if request.call_id != RAW_ID:
            limit = MAX_TOKENS[request.task]
            if (
                answer.completion_tokens is not None
                and answer.completion_tokens > limit
            ):
                found.append(f"{label}: {answer.completion_tokens} output tokens")
        if answer.prompt_tokens is None or answer.completion_tokens is None:
            found.append(f"{label}: no token usage reported")
        if not answer.served_model:
            found.append(f"{label}: no model name reported")
    return found


def describe(answer: LLMResponse) -> str:
    """Usage of one answer, on one line."""
    cost = "" if answer.cost_usd is None else f", ${answer.cost_usd:.6f}"
    return (
        f"{answer.prompt_tokens} in ({answer.cached_tokens} cached), "
        f"{answer.completion_tokens} out ({answer.reasoning_tokens} reasoning), "
        f"{answer.latency_s:.2f}s{cost}, provider {answer.provider}, "
        f"model {answer.served_model}"
    )


def report(name: str, batch: list[LLMRequest], answers: list[LLMResponse]) -> None:
    """Means per task."""
    for task in MAX_TOKENS:
        mine = [a for r, a in zip(batch, answers) if r.task == task and not a.error]
        if not mine:
            continue
        cached = [a.cached_tokens for a in mine if a.cached_tokens is not None]
        cache = f"{mean(cached):.0f} cached" if cached else "cache not reported"
        costs = [a.cost_usd for a in mine if a.cost_usd is not None]
        cost = f", ${sum(costs):.5f}" if costs else ""
        print(
            f"{name} {task:9s}: {mean(a.prompt_tokens or 0 for a in mine):.0f} in "
            f"({cache}), {mean(a.completion_tokens or 0 for a in mine):.0f} out, "
            f"{mean(a.latency_s for a in mine):.2f}s{cost}"
        )


async def check(client: LLMClient, batch: list[LLMRequest], show: bool) -> list[str]:
    """The raw call, then two rounds of real calls."""
    found: list[str] = []
    raw = raw_request(batch[0])
    (answer,) = await client.complete([raw])
    print(f"raw call: {answer.text!r}\n  {describe(answer)}")
    found += problems([raw], [answer])
    total = answer.cost_usd or 0.0
    for name in ("first ", "second"):
        answers = await client.complete(batch)
        report(name, batch, answers)
        found += problems(batch, answers)
        total += sum(a.cost_usd or 0.0 for a in answers)
        if show and name == "first ":
            for request, reply in zip(batch, answers):
                prompt = "\n".join(m.content for m in request.messages)
                _, error = parse_output(request.task, reply.text)
                print(
                    f"\n=== {request.call_id}: {len(prompt) // 4} prompt tokens (est.)"
                )
                print(f"schema: {'valid' if error is None else error}")
                print(f"usage: {describe(reply)}")
                print(f"output: {reply.text}")
            print()
    served = {a.served_model for a in answers if a.served_model}
    providers = {a.provider for a in answers if a.provider}
    print(f"Served model: {', '.join(sorted(served)) or 'unknown'}")
    print(f"Provider: {', '.join(sorted(providers)) or 'not reported'}")
    print(f"Total cost of the check: ${total:.5f}")
    if not any(a.cached_tokens for a in answers):
        # Slower, never wrong: hybrid models (Qwen3.6) cache whole blocks of ~1,000
        # tokens, longer than some of these prompts.
        print(
            "WARN no cached tokens reported in the second round (vLLM: start it with "
            "--enable-prompt-tokens-details; the shared prefix may be shorter than a "
            "cache block)"
        )
    return found


def make_client(args: argparse.Namespace) -> LLMClient:
    """The client of the run command, with the same presets."""
    backend: Backend = args.backend
    model = args.model or (OPENROUTER_MODEL if backend == "openrouter" else None)
    extra = args.extra_body
    if backend == "openrouter":
        extra = openrouter_body(args.openrouter_provider) | (extra or {})
    options = RunOptions(
        tasks={},
        json_mode=args.json_mode,
        extra_body=extra,
        max_retries=args.max_retries,
        limits=BudgetLimits(),
    )
    choice = ModelChoice(backend=backend, model=model, base_url=args.base_url)
    return build_client(choice, options, api_key(None, backend))


def main(argv: list[str] | None = None) -> None:
    """Run the checks and print what failed."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--event", type=Path, default=ROOT / "config/events/rumor.yaml")
    parser.add_argument(
        "--backend",
        choices=[b for b in get_args(Backend) if b != "mock"],
        default="openai",
    )
    parser.add_argument("--openrouter-provider", default=OPENROUTER_PROVIDER)
    parser.add_argument("--npcs", type=int, default=2, help="NPCs to build calls for")
    parser.add_argument("--show", action="store_true", help="print every output")
    add_model_options(parser)
    args = parser.parse_args(argv)
    if args.backend != "openrouter" and not args.model:
        parser.error("--model (or VILLAGE_MODEL) is required")
    client = make_client(args)
    found = asyncio.run(check(client, requests(args.event, args.npcs), args.show))
    for problem in found:
        print(f"FAIL {problem}")
    if found:
        sys.exit(1)
    print("All checks passed.")


if __name__ == "__main__":
    main()
