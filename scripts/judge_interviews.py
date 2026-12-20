"""Preview an interview batch offline, run an explicitly confirmed batch or audit it."""

import argparse
import os
import re
from pathlib import Path

from village.evaluation import judge_runner as runner


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, default=Path("runs/interview_export"))
    parser.add_argument(
        "--run-name", default="judge-v04", help="folder name under runs/"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--audit", action="store_true", help="only replay saved receipts")
    mode.add_argument(
        "--execute", metavar="BATCH_ID", help="send paid requests to DeepSeek"
    )
    parser.add_argument(
        "--max-calls", type=int, help="new calls allowed in this invocation"
    )
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", args.run_name):
        parser.error("use a simple run name")
    if args.execute is None and args.max_calls is not None:
        parser.error("--max-calls is only valid with --execute")
    folder = Path("runs") / args.run_name
    _, cases = runner.read_cases(args.export)
    jobs = runner.plan(cases)
    done = len(runner.inspect_run(jobs, folder))
    remaining = len(jobs["calls"]) - done
    print(f"Batch ID: {jobs['id']}")
    print(f"Cases: {len(cases)}. Saved attempts: {done}. Unsent requests: {remaining}.")
    if args.audit:
        runner.audit(jobs, folder)
        print(f"Verified ratings and summary in {folder}")
        return
    if args.execute is None:
        print("Offline preview. No requests sent.")
        return
    if args.execute != jobs["id"] or not args.max_calls or args.max_calls < 1:
        parser.error("use the displayed batch ID and a positive --max-calls")
    if not remaining:
        print("No new requests. Use --audit to check results.")
        return
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        parser.error("DEEPSEEK_API_KEY is required for paid execution")

    sent = runner.execute(
        jobs,
        folder,
        args.execute,
        args.max_calls,
        lambda body: runner.send_request(body, key),
    )
    print(f"New calls: {sent}. Unsent requests: {remaining - sent}.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(str(error)) from None
