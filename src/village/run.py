"""Command line entry point: python -m village.run --event ... --backend mock"""

import argparse
import asyncio
import sys
from pathlib import Path
from typing import get_args

from village.config import load_config
from village.errors import ReplayMismatch, RunStopped
from village.llm.budget import Budget
from village.llm.build import add_model_options, build_clients
from village.models.content import PromptStyle, ResolvedConfig
from village.models.llm_io import Task
from village.models.options import (
    OPENROUTER_MODEL,
    OPENROUTER_PROVIDER,
    Backend,
    BudgetLimits,
    ModelChoice,
    RunOptions,
    openrouter_body,
)
from village.recording.report import format_summary
from village.recording.resume import KnownLogs, recover_logs
from village.recording.run_dir import create_run_dir, load_run_dir
from village.sim.engine import run_simulation

TASKS = get_args(Task)
PILOT_DIR = "pilot"
BACKENDS = get_args(Backend)


def build_parser() -> argparse.ArgumentParser:
    """All command line options."""
    parser = argparse.ArgumentParser(description="Run a village simulation.")
    parser.add_argument("--event", type=Path, help="an event file of config/events/")
    parser.add_argument(
        "--resume",
        type=Path,
        metavar="RUN_DIR",
        help="continue an interrupted run; only the limits may change",
    )
    parser.add_argument(
        "--allow-draft", action="store_true", help="run an event that still has TODOs"
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        help="world, roles and lores; by default the config folder above the event",
    )
    parser.add_argument(
        "--pilot",
        action="store_true",
        help="a trial run: written to <runs-dir>/pilot/, never used as training data",
    )
    parser.add_argument("--days", type=int, help="override the event length")
    parser.add_argument("--seed", type=int, help="override the event seed")
    parser.add_argument("--prompt-style", choices=get_args(PromptStyle))
    parser.add_argument(
        "--embeddings", action="store_true", help="retrieve memories by meaning"
    )
    parser.add_argument(
        "--normalize-memory",
        action="store_true",
        help="stretch recency, importance and relevance to 0..1 before weighting",
    )
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--quiet", action="store_true", help="no progress bar")
    parser.add_argument("--backend", choices=BACKENDS, default="mock")
    parser.add_argument(
        "--openrouter-provider",
        default=OPENROUTER_PROVIDER,
        help="the only provider OpenRouter may use (no fallback)",
    )
    add_model_options(parser)
    add_limit_options(parser)
    for task in TASKS:
        group = parser.add_argument_group(f"overrides for the {task} task")
        group.add_argument(f"--{task}-backend", choices=BACKENDS)
        group.add_argument(f"--{task}-model")
        group.add_argument(f"--{task}-base-url")
    return parser


def add_limit_options(parser: argparse.ArgumentParser) -> None:
    """When to stop spending."""
    limits = parser.add_argument_group("limits, checked before every batch of calls")
    limits.add_argument("--max-cost-usd", type=float)
    limits.add_argument("--max-tokens-total", type=int)
    limits.add_argument("--price-in", type=float, help="dollars per million tokens")
    limits.add_argument("--price-out", type=float, help="dollars per million tokens")


def build_options(args: argparse.Namespace) -> RunOptions:
    """What the command line says about models."""
    tasks = {}
    for task in TASKS:
        backend, model, base_url = (
            getattr(args, f"{task}_{name}") or getattr(args, name)
            for name in ("backend", "model", "base_url")
        )
        is_mock = backend == "mock"
        if backend == "openrouter":
            model = model or OPENROUTER_MODEL
        tasks[task] = ModelChoice(
            backend=backend,
            model="mock" if is_mock else model,
            base_url=None if is_mock else base_url,
        )
    routed = any(choice.backend == "openrouter" for choice in tasks.values())
    extra_body = args.extra_body
    if routed:
        # The preset first: anything given with --extra-body wins.
        extra_body = openrouter_body(args.openrouter_provider) | (extra_body or {})
    return RunOptions(
        tasks=tasks,
        json_mode=args.json_mode,
        extra_body=extra_body,
        max_retries=args.max_retries,
        limits=build_limits(args, BudgetLimits(cost_reported=routed)),
        pilot=args.pilot,
    )


def build_limits(args: argparse.Namespace, saved: BudgetLimits) -> BudgetLimits:
    """Limits of the command line; the others keep their saved value."""
    given = {
        "price_in": args.price_in,
        "price_out": args.price_out,
        "max_cost_usd": args.max_cost_usd,
        "max_tokens": args.max_tokens_total,
    }
    given = {name: value for name, value in given.items() if value is not None}
    return BudgetLimits.model_validate(saved.model_dump() | given)


def apply_overrides(config: ResolvedConfig, args: argparse.Namespace) -> None:
    """Command line values win over the event file."""
    if args.days is not None:
        config.scenario.days = args.days
    if args.seed is not None:
        config.scenario.seed = args.seed
    if args.prompt_style is not None:
        config.scenario.settings.prompt_style = args.prompt_style
    if args.embeddings:
        config.scenario.settings.retrieval.relevance = "embedding"
    if args.normalize_memory:
        config.scenario.settings.retrieval.normalize = True


def start(
    args: argparse.Namespace,
) -> tuple[ResolvedConfig, RunOptions, Path, KnownLogs]:
    """Prepare a new run."""
    config = load_config(args.event, args.config_dir, allow_draft=args.allow_draft)
    apply_overrides(config, args)
    options = build_options(args)
    build_clients(options)  # complains about missing options before creating a folder
    runs_dir = args.runs_dir / PILOT_DIR if args.pilot else args.runs_dir
    run_dir = create_run_dir(runs_dir, config, options)
    return config, options, run_dir, KnownLogs()


def resume(
    args: argparse.Namespace,
) -> tuple[ResolvedConfig, RunOptions, Path, KnownLogs]:
    """Prepare an interrupted run to go on."""
    config, options = load_run_dir(args.resume)
    options.limits = build_limits(args, options.limits)
    return config, options, args.resume, recover_logs(args.resume)


def main(argv: list[str] | None = None) -> None:
    """Run one simulation and print its summary."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if (args.event is None) == (args.resume is None):
        parser.error("give either --event or --resume")
    try:
        config, options, run_dir, known = (resume if args.resume else start)(args)
    except (ValueError, FileNotFoundError) as error:
        sys.exit(str(error))
    clients, budget = build_clients(options), Budget(options.limits)
    try:
        summary = asyncio.run(
            run_simulation(
                config,
                clients,
                run_dir,
                budget,
                known,
                None if args.quiet else sys.stderr,
            )
        )
    except RunStopped as stop:
        sys.exit(
            f"Stopped ({type(stop).__name__}): {stop}\n"
            f"Continue with: python -m village.run --resume {run_dir}"
        )
    except ReplayMismatch as error:
        sys.exit(
            f"Cannot resume {run_dir}: {error}.\nThe code or the files changed since "
            "the run started. Nothing was lost. If only events.jsonl is damaged, delete "
            "it: it will be rebuilt from calls.jsonl."
        )
    print(format_summary(summary))
    print(f"Logs: {run_dir}")


if __name__ == "__main__":
    main()
