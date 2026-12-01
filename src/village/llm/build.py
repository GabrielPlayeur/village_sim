"""Command line options that choose a model, shared by the run and the scripts."""

import argparse
import json
import os
import sys
from typing import get_args

from village.llm.client import LLMClient
from village.llm.mock import MockLLM
from village.llm.openai_compat import JsonMode, OpenAICompatClient

BACKENDS = ("mock", "openai")


def add_model_options(parser: argparse.ArgumentParser) -> None:
    """Where the model lives and how to ask it for JSON."""
    parser.add_argument("--model", default=os.environ.get("VILLAGE_MODEL"))
    parser.add_argument("--base-url", default=os.environ.get("VILLAGE_BASE_URL"))
    parser.add_argument("--json-mode", choices=get_args(JsonMode), default="schema")
    parser.add_argument("--extra-body", type=json.loads, help="JSON added to API calls")


def build_client(
    args: argparse.Namespace,
    backend: str,
    model: str | None,
    base_url: str | None,
    key: str | None,
) -> LLMClient:
    """A client for one backend, or exit with an explanation."""
    if backend == "mock":
        return MockLLM()
    if not model:
        sys.exit("--model (or VILLAGE_MODEL) is required to call an API")
    return OpenAICompatClient(
        model, base_url, key, json_mode=args.json_mode, extra_body=args.extra_body
    )


def api_key(task: str | None = None) -> str | None:
    """The key of a task, else the common one. Keys never come from the command line."""
    env = os.environ
    return (
        (env.get(f"VILLAGE_{task.upper()}_API_KEY") if task else None)
        or env.get("VILLAGE_API_KEY")
        or env.get("OPENAI_API_KEY")
    )
