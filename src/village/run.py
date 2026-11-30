"""Command line entry point: python -m village.run --scenario ... --backend mock"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import get_args

from village.config import load_config
from village.llm.caller import BackendDown
from village.llm.client import LLMClient
from village.llm.mock import MockLLM
from village.llm.openai_compat import JsonMode, OpenAICompatClient
from village.models.content import PromptStyle, ResolvedConfig
from village.models.llm_io import Task
from village.recording.report import format_summary
from village.recording.run_dir import create_run_dir
from village.sim.engine import run_simulation

TASKS = get_args(Task)
BACKENDS = ("mock", "openai")


def build_parser() -> argparse.ArgumentParser:
    """All command line options."""
    parser = argparse.ArgumentParser(description="Run a village simulation.")
    parser.add_argument("--scenario", type=Path, required=True)
    parser.add_argument("--days", type=int, help="override the scenario length")
    parser.add_argument("--seed", type=int, help="override the scenario seed")
    parser.add_argument("--prompt-style", choices=get_args(PromptStyle))
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--backend", choices=BACKENDS, default="mock")
    parser.add_argument("--model", default=os.environ.get("VILLAGE_MODEL"))
    parser.add_argument("--base-url", default=os.environ.get("VILLAGE_BASE_URL"))
    parser.add_argument("--json-mode", choices=get_args(JsonMode), default="schema")
    parser.add_argument("--extra-body", type=json.loads, help="JSON added to API calls")
    for task in TASKS:
        group = parser.add_argument_group(f"overrides for the {task} task")
        group.add_argument(f"--{task}-backend", choices=BACKENDS)
        group.add_argument(f"--{task}-model")
        group.add_argument(f"--{task}-base-url")
    return parser


def build_clients(args: argparse.Namespace) -> dict[str, LLMClient]:
    """One client per task; tasks with the same settings share a client."""
    shared: dict[tuple, LLMClient] = {}
    clients = {}
    for task in TASKS:
        settings = tuple(
            getattr(args, f"{task}_{name}") or getattr(args, name)
            for name in ("backend", "model", "base_url")
        ) + (_api_key(task),)
        if settings not in shared:
            shared[settings] = _build_client(args, *settings)
        clients[task] = shared[settings]
    return clients


def _build_client(
    args: argparse.Namespace,
    backend: str,
    model: str | None,
    base_url: str | None,
    key: str | None,
) -> LLMClient:
    if backend == "mock":
        return MockLLM()
    if not model:
        sys.exit("--model (or VILLAGE_MODEL) is required with the openai backend")
    return OpenAICompatClient(
        model, base_url, key, json_mode=args.json_mode, extra_body=args.extra_body
    )


def _api_key(task: str) -> str | None:
    env = os.environ
    return (
        env.get(f"VILLAGE_{task.upper()}_API_KEY")
        or env.get("VILLAGE_API_KEY")
        or env.get("OPENAI_API_KEY")
    )


def apply_overrides(config: ResolvedConfig, args: argparse.Namespace) -> None:
    """Command line values win over the scenario file."""
    if args.days is not None:
        config.scenario.days = args.days
    if args.seed is not None:
        config.scenario.seed = args.seed
    if args.prompt_style is not None:
        config.scenario.settings.prompt_style = args.prompt_style


def main(argv: list[str] | None = None) -> None:
    """Run one simulation and print its summary."""
    args = build_parser().parse_args(argv)
    config = load_config(args.scenario)
    apply_overrides(config, args)
    clients = build_clients(args)
    models = sorted({client.model for client in clients.values()})
    run_dir = create_run_dir(args.runs_dir, config, "+".join(models))
    try:
        summary = asyncio.run(run_simulation(config, clients, run_dir))
    except BackendDown as error:
        sys.exit(f"Aborted, partial logs in {run_dir}: {error}")
    print(format_summary(summary))
    print(f"Logs: {run_dir}")


if __name__ == "__main__":
    main()
