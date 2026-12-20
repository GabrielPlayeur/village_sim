"""Build blinded v0.4 requests, checkpoint each attempt and replay locally."""

import csv
import http.client
import io
import json
from pathlib import Path

from village.evaluation.judge_v04 import _unique_object, messages, validate_decision
from village.evaluation.judge_v04_repair import recover
from village.evaluation.judge_v04_summary import MODELS
from village.evaluation.protocol import (
    _PairDecision,
    _SingleDecision,
    _read_export,
    digest,
    save_json,
)
from village.evaluation.ratings import COLUMNS, CONDITION, TASK_AXES, summaries

MODEL = "deepseek-flash"


def request(item, task):
    return {
        "model": MODEL,
        "temperature": 0,
        "thinking": {"type": "disabled"},
        "max_tokens": 8192,
        "response_format": {"type": "json_object"},
        "messages": messages(item, task),
    }


def read_cases(folder):
    """Pair only complete interviews. Keep the key outside the judge payload."""
    hashes, samples, meta, pairs = _read_export(folder)
    cases, seen = [], set()
    for pair in pairs:
        if pair["kind"] != "start_end":
            continue
        a, b = pair["left_id"], pair["right_id"]
        start, end = meta[a], meta[b]
        if (
            start["phase"] != "start"
            or end["phase"] != "end"
            or pair["both_valid"] != "True"
            or start["valid"] is not True
            or end["valid"] is not True
            or a in seen
            or b in seen
            or any(start[k] != end[k] for k in (*CONDITION[:-1], "run_id", "question"))
        ):
            raise ValueError("invalid or repeated interview pair")
        seen.update((a, b))
        fields = {k: start[k] for k in CONDITION[:-1]}
        fields["retry_free"] = start["retry_count"] == end["retry_count"] == 0
        cases.append((fields, dict(start=samples[a], end=samples[b])))
    if seen != samples.keys() or not cases:
        raise ValueError("incomplete or empty interview export")
    return hashes, cases


def plan(cases):
    """Hash all bodies before any requests. Support subsets of the study models."""
    calls, seen = [], set()
    for i, (fields, item) in enumerate(cases):
        condition = tuple(fields[k] for k in CONDITION[:-1])
        if condition in seen or fields["model"] not in MODELS:
            raise ValueError("duplicate condition or unsupported model")
        seen.add(condition)
        for task in TASK_AXES:
            body = request(item, task)
            calls.append(dict(index=i, task=task, request_sha256=digest(body)))
    if not calls:
        raise ValueError("empty batch")
    return dict(id=digest([[c[0] for c in cases], calls]), cases=cases, calls=calls)


def send_request(body, key):
    """One HTTPS request to the fixed endpoint, with no redirects or SDK headers."""
    connection = http.client.HTTPSConnection("api.deepseek.com", timeout=150)
    try:
        connection.request(
            "POST",
            "/chat/completions",
            body=json.dumps(body, allow_nan=False, ensure_ascii=False).encode(),
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
            },
        )
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"provider status {response.status}")
        return unpack(json.loads(response.read(), object_pairs_hook=_unique_object))
    finally:
        connection.close()


def unpack(reply):
    """Retain the output and usage only. Reject evidence of a mode change."""
    choice = reply["choices"][0]
    usage = reply.get("usage") or {}
    details = usage.get("completion_tokens_details") or {}
    if (
        reply["model"] != MODEL
        or choice["message"].get("reasoning_content")
        or details.get("reasoning_tokens")
    ):
        raise ValueError("unexpected response settings")
    return dict(
        model=reply["model"],
        raw=choice["message"]["content"],
        finish_reason=choice["finish_reason"],
        usage=usage,
    )


def assess(task, item, receipt):
    """Return original status, optional recovery rule and usable decision."""
    if receipt.get("error"):
        return "error", "", None
    if receipt["model"] != MODEL:
        raise ValueError("unexpected model")
    raw = receipt["raw"]
    if (
        receipt["finish_reason"] != "stop"
        or not isinstance(raw, str)
        or not raw.strip()
    ):
        return "invalid_format", "", None
    try:
        json.loads(raw, object_pairs_hook=_unique_object)
        schema = _SingleDecision if task == "single" else _PairDecision
        schema.model_validate_json(raw)
    except ValueError:
        fixed = recover(task, item, raw)
        if fixed:
            return "invalid_format", fixed["rule"], fixed["decision"]
        return "invalid_format", "", None
    try:
        return "ok", "", validate_decision(task, item, raw)
    except ValueError:
        return "invalid_quote", "", None


def _path(folder, index):
    return folder / "receipts" / f"{index:06d}.json"


def inspect_run(jobs, folder):
    """Check every previous claim before allowing another call in this directory."""
    saved = {}
    for index, call in enumerate(jobs["calls"], 1):
        path = _path(folder, index)
        if not path.exists():
            continue
        receipt = json.loads(path.read_bytes(), object_pairs_hook=_unique_object)
        if receipt.get("batch") != jobs["id"] or receipt.get("call") != call:
            raise ValueError("receipt or batch mismatch")
        if "response" not in receipt:
            raise ValueError(f"unresolved attempt {index}, check before proceeding")
        saved[index] = receipt["response"]
    if len(list((folder / "receipts").glob("*.json"))) != len(saved):
        raise ValueError("unexpected receipt files")
    progress = folder / "progress.json"
    if progress.exists():
        marker = json.loads(progress.read_bytes(), object_pairs_hook=_unique_object)
        if marker != dict(batch=jobs["id"], last_claimed=len(saved)) or set(
            saved
        ) != set(range(1, len(saved) + 1)):
            raise ValueError("missing or mismatched receipt, inspect the run directory")
    elif (
        saved or (folder / "ratings.csv").exists() or (folder / "summary.json").exists()
    ):
        raise ValueError("missing batch progress record")
    return saved


def execute(jobs, folder, approval, max_calls, send):
    """Claim requests exclusively before sending. Never retry an occupied slot."""
    if approval != jobs["id"] or type(max_calls) is not int or max_calls < 1:
        raise ValueError("confirm the batch ID and set a positive call limit")
    saved = inspect_run(jobs, folder)
    (folder / "receipts").mkdir(mode=0o700, parents=True, exist_ok=True)
    sent = 0
    for index, call in enumerate(jobs["calls"], 1):
        if index in saved:
            continue
        if sent == max_calls:
            break
        item = jobs["cases"][call["index"]][1]
        body = request(item, call["task"])
        if digest(body) != call["request_sha256"]:
            raise ValueError("prompt or payload changed")
        path = _path(folder, index)
        claim = dict(batch=jobs["id"], call=call)
        with path.open("x", encoding="utf-8") as file:
            json.dump(claim, file)
        save_json(folder / "progress.json", dict(batch=jobs["id"], last_claimed=index))
        try:
            response = send(body)
        except Exception as error:
            # Never persist error strings containing HTTP headers or request data.
            save_json(path, dict(claim, response=dict(error=type(error).__name__)))
            raise ValueError(f"stopped after failed attempt {index}") from None
        save_json(path, dict(claim, response=response))
        sent += 1
    return sent


def build_records(jobs, saved):
    """Revalidate raw responses and retain the strict and recovered denominators."""
    if set(saved) != set(range(1, len(jobs["calls"]) + 1)):
        raise ValueError("incomplete batch")
    records = [dict(fields) for fields, _ in jobs["cases"]]
    for i, call in enumerate(jobs["calls"], 1):
        j, task = call["index"], call["task"]
        row, item = records[j], jobs["cases"][j][1]
        status, rule, value = assess(task, item, saved[i])
        row[f"{task}_status"] = status
        row[f"{task}_rule"] = rule
        for axis in TASK_AXES[task]:
            row[axis] = value[axis]["score"] if value else None
    return records


def audit(jobs, folder: Path):
    records = build_records(jobs, inspect_run(jobs, folder))
    table = io.StringIO()
    writer = csv.DictWriter(table, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    files = {
        "ratings.csv": table.getvalue(),
        "summary.json": json.dumps(summaries(records), indent=2, allow_nan=False)
        + "\n",
    }
    for name, body in files.items():
        path = folder / name
        if path.exists():
            if path.read_bytes() != body.encode():
                raise ValueError(f"refusing to replace {name}")
        else:
            with path.open("x", encoding="utf-8", newline="") as file:
                file.write(body)
