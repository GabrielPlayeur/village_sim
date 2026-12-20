"""Descriptive checks on the archived interviews, independent of the judge."""

from collections import Counter, defaultdict
from statistics import mean

from village.agents.retrieval import keywords


def distance(left, right):
    """Use the same keyword Jaccard distance as the engine's change measure."""
    a, b = keywords(left), keywords(right)
    return 1 - len(a & b) / len(a | b) if a | b else 0.0


def sampling_baseline(samples, meta, pairs):
    """Use a common set of complete two-seed conditions for both distances."""
    ends, controls = {}, set()
    fields = ("event", "npc", "question_id", "model")
    for pair in pairs:
        kind = pair["kind"]
        if kind not in {"start_end", "start_start"}:
            continue
        a, b = pair["left_id"], pair["right_id"]
        left, right = meta[a], meta[b]
        if left["phase"] != "start" or any(left[k] != right[k] for k in fields):
            raise ValueError("inconsistent pairing")
        if (
            pair["retry_free"] != "True"
            or pair["both_valid"] != "True"
            or any(r["retry_count"] or not r["valid"] for r in (left, right))
        ):
            continue
        if kind == "start_end":
            if right["phase"] != "end" or left["seed"] != right["seed"] or a in ends:
                raise ValueError("duplicate or mismatched trajectory")
            ends[a] = b
        elif pair["same_prompt"] == "True":
            if (
                right["phase"] != "start"
                or left["seed"] >= right["seed"]
                or (a, b) in controls
                or samples[a]["messages"] != samples[b]["messages"]
                or any(
                    left[k] != right[k]
                    for k in ("served_model", "temperature", "settings_sha256")
                )
            ):
                raise ValueError("duplicate or mismatched control")
            controls.add((a, b))

    def delta(a, b):
        return distance(
            samples[a]["response"]["answer"], samples[b]["response"]["answer"]
        )

    groups = defaultdict(list)
    for a, b in sorted(controls):
        if a in ends and b in ends:
            observed = (delta(a, ends[a]) + delta(b, ends[b])) / 2
            groups[meta[a]["model"]].append((delta(a, b), observed))
    if not groups:
        return []
    groups["ALL"] = [pair for rows in groups.values() for pair in rows]
    return [
        dict(
            model=k,
            conditions=len(rows),
            start_start=mean(x for x, _ in rows),
            start_end=mean(y for _, y in rows),
        )
        for k, rows in sorted(
            groups.items(), key=lambda item: (item[0] == "ALL", item[0])
        )
    ]


def citation_audit(samples, meta):
    """Count ID availability before filtering. No semantic judgment is inferred."""
    groups = defaultdict(Counter)
    for uid, r in meta.items():
        if not r["valid"]:
            continue
        shown = set(r["visible_memory_ids"])
        ids = samples[uid]["response"]["because_memory_ids"]
        kept = list(dict.fromkeys(i for i in ids if i in shown))
        unknown = sum(i not in shown for i in ids)
        if kept != r["because_memory_ids"] or unknown != r["dropped"].get(
            "unknown_memory", 0
        ):
            raise ValueError("citation counts differ from the archive")
        counts = dict(
            answers=1,
            with_visible=int(bool(shown)),
            with_citations=int(bool(ids)),
            with_kept=int(bool(kept)),
            with_unknown=int(unknown > 0),
            mixed=int(bool(kept) and unknown > 0),
            without_visible_with_unknown=int(not shown and unknown > 0),
            raw_ids=len(ids),
            unknown_ids=unknown,
        )
        for name in (r["model"], "ALL"):
            groups[name, r["phase"]].update(counts)

    result = []
    for model, phase in sorted(
        groups, key=lambda k: (k[0] == "ALL", k[0], k[1] == "end")
    ):
        counts = groups[model, phase]
        total_ids = counts["raw_ids"]
        result.append(
            dict(
                model=model,
                phase=phase,
                **counts,
                unknown_answer_rate=counts["with_unknown"] / counts["answers"],
                unknown_id_rate=counts["unknown_ids"] / total_ids
                if total_ids
                else None,
            )
        )
    return result
