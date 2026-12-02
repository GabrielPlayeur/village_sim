"""Turn command line options into model clients, for the run and the scripts."""

import argparse
import json
import os
import sys
from typing import get_args

from village.llm.client import LLMClient
from village.llm.mock import MockLLM
from village.llm.openai_compat import OpenAICompatClient
from village.models.options import OPENROUTER_URL, JsonMode, ModelChoice, RunOptions


def add_model_options(parser: argparse.ArgumentParser) -> None:
    """Where the model lives and how to ask it for JSON."""
    parser.add_argument("--model", default=os.environ.get("VILLAGE_MODEL"))
    parser.add_argument("--base-url", default=os.environ.get("VILLAGE_BASE_URL"))
    parser.add_argument("--json-mode", choices=get_args(JsonMode), default="schema")
    parser.add_argument("--extra-body", type=json.loads, help="JSON added to API calls")
    parser.add_argument(
        "--max-retries", type=int, default=8, help="per API call, with growing waits"
    )


def build_clients(options: RunOptions) -> dict[str, LLMClient]:
    """One client per task; tasks with the same settings share a client."""
    shared: dict[tuple, LLMClient] = {}
    clients = {}
    for task, choice in options.tasks.items():
        key = api_key(task, choice.backend)
        settings = (choice.backend, choice.model, choice.base_url, key)
        if settings not in shared:
            shared[settings] = build_client(choice, options, key)
        clients[task] = shared[settings]
    return clients


def build_client(
    choice: ModelChoice, options: RunOptions | argparse.Namespace, key: str | None
) -> LLMClient:
    """A client for one model, or exit with an explanation."""
    if choice.backend == "mock":
        return MockLLM()
    if not choice.model:
        sys.exit("--model (or VILLAGE_MODEL) is required to call an API")
    if choice.backend == "openrouter" and not key:
        sys.exit(
            "OPENROUTER_API_KEY is not set in this shell (see docs/openrouter.md). "
            "It is read from the environment only."
        )
    return OpenAICompatClient(
        choice.model,
        choice.base_url or (OPENROUTER_URL if choice.backend == "openrouter" else None),
        key,
        json_mode=options.json_mode,
        extra_body=options.extra_body,
        max_retries=options.max_retries,
    )


def api_key(task: str | None = None, backend: str | None = None) -> str | None:
    """The key of a task, else the common one. Keys never come from the command line."""
    env = os.environ
    if backend == "openrouter":
        return env.get("OPENROUTER_API_KEY")
    return (
        (env.get(f"VILLAGE_{task.upper()}_API_KEY") if task else None)
        or env.get("VILLAGE_API_KEY")
        or env.get("OPENAI_API_KEY")
    )
