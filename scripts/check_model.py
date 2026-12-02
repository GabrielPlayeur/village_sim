"""Check a served model before any real run: thinking, output length, cache and usage.

Example (vLLM on the server, see scripts/serve_teacher.sh):
  python scripts/check_model.py --base-url http://localhost:8000/v1 --model qwen3.6-35b-a3b

Sends the decide and speak prompts of every NPC of an event at tick 0, twice, and checks:
- no answer contains a reasoning block (thinking must be off);
- answers are valid JSON for their task, and stay short (decide about 60-150 tokens);
- the backend reports token usage, the exact model name, and cached prompt tokens
  (the second round should be mostly cached: vLLM needs --enable-prompt-tokens-details).
Exits with 1 if a check fails. Nothing is written to runs/.
"""

import argparse
import asyncio
import sys
from pathlib import Path
from statistics import mean

from village.agents.contexts import decide_context, speak_context
from village.agents.prompts import render
from village.config import load_config
from village.llm.build import add_model_options, api_key
from village.llm.client import LLMRequest, LLMResponse
from village.llm.openai_compat import OpenAICompatClient
from village.llm.parsing import parse_output
from village.models.activity import Trigger
from village.models.llm_io import output_schema
from village.world.state import initial_state

ROOT = Path(__file__).parent.parent
MAX_DECIDE_TOKENS = 200  # far above what a 20-word reason and an action need
MAX_SPEAK_TOKENS = 150


def requests(event: Path) -> list[LLMRequest]:
    """A decide and a speak request per NPC, as the engine would send them at tick 0."""
    config = load_config(event, allow_draft=True)
    settings = config.scenario.settings
    state = initial_state(config)
    npcs = list(state.npcs.values())
    free = [Trigger(type="activity_ended", detail="You are free now.")]
    result = []
    for index, npc in enumerate(npcs):
        partner = npcs[(index + 1) % len(npcs)]
        contexts = {
            "decide": decide_context(state, settings, npc, free),
            "speak": speak_context(state, settings, npc, partner, [], 4, "the news"),
        }
        for task, context in contexts.items():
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
                    max_tokens=settings.max_tokens,
                    seed=0,
                )
            )
    return result


def problems(batch: list[LLMRequest], answers: list[LLMResponse]) -> list[str]:
    """What is wrong with one round of answers."""
    found = []
    for request, answer in zip(batch, answers):
        label = request.call_id
        if answer.error:
            found.append(f"{label}: {answer.error}")
            continue
        if answer.thinking:
            found.append(f"{label}: the answer contains a reasoning block")
        _, error = parse_output(request.task, answer.text)
        if error:
            found.append(f"{label}: {error}: {answer.text[:200]!r}")
        limit = MAX_DECIDE_TOKENS if request.task == "decide" else MAX_SPEAK_TOKENS
        if answer.completion_tokens is not None and answer.completion_tokens > limit:
            found.append(f"{label}: {answer.completion_tokens} output tokens")
        if answer.prompt_tokens is None or answer.completion_tokens is None:
            found.append(f"{label}: no token usage reported")
        if not answer.served_model:
            found.append(f"{label}: no model name reported")
    return found


def report(name: str, batch: list[LLMRequest], answers: list[LLMResponse]) -> None:
    """Means per task."""
    for task in ("decide", "speak"):
        mine = [a for r, a in zip(batch, answers) if r.task == task and not a.error]
        if not mine:
            continue
        cached = [a.cached_tokens for a in mine if a.cached_tokens is not None]
        cache = f"{mean(cached):.0f} cached" if cached else "cache not reported"
        print(
            f"{name} {task:6s}: {mean(a.prompt_tokens or 0 for a in mine):.0f} in "
            f"({cache}), {mean(a.completion_tokens or 0 for a in mine):.0f} out, "
            f"{mean(a.latency_s for a in mine):.2f}s"
        )


async def check(client: OpenAICompatClient, batch: list[LLMRequest]) -> list[str]:
    """Two rounds: the second one should hit the cache."""
    found: list[str] = []
    for name in ("first ", "second"):
        answers = await client.complete(batch)
        report(name, batch, answers)
        found += problems(batch, answers)
    served = {a.served_model for a in answers if a.served_model}
    print(f"Served model: {', '.join(sorted(served)) or 'unknown'}")
    if not any(a.cached_tokens for a in answers):
        found.append(
            "no cached tokens reported in the second round: start vLLM with "
            "--enable-prompt-tokens-details (and prefix caching, on by default)"
        )
    sample = next((a.text for a in answers if not a.error), "")
    print(f"Example answer: {sample[:300]}")
    return found


def main(argv: list[str] | None = None) -> None:
    """Run the checks and print what failed."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--event", type=Path, default=ROOT / "config/events/rumor.yaml")
    add_model_options(parser)
    args = parser.parse_args(argv)
    if not args.model:
        parser.error("--model (or VILLAGE_MODEL) is required")
    client = OpenAICompatClient(
        args.model,
        args.base_url,
        api_key(),
        json_mode=args.json_mode,
        extra_body=args.extra_body,
        max_retries=args.max_retries,
    )
    found = asyncio.run(check(client, requests(args.event)))
    for problem in found:
        print(f"FAIL {problem}")
    if found:
        sys.exit(1)
    print("All checks passed.")


if __name__ == "__main__":
    main()
