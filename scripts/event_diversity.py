"""How different a set of events is: the less alike, the less correlated the training data.

Example:
  python scripts/event_diversity.py config/events/drafts/*.yaml config/events/*.yaml

Looks at what was drawn (lores, names, traits, relationships) and, where a model already
wrote them, at the texts (backstories, goals, secrets, notes). Prints a report and the
most alike pairs of events, and exits with 1 when something crosses a threshold:
- a lore used much more than the others;
- two events whose casts are too alike (same names in the same roles, same traits, same
  relationship structure);
- two written texts that say almost the same thing, in two events or in one;
Twins (build_village.py --twin) share their people on purpose and are not compared.
- phrases that come back in many backstories (a writer's habits).
"""

import argparse
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path
from statistics import mean

from village.agents.retrieval import keywords
from village.config import load_event
from village.models.event import TODO, EventFile

CAST_LIMIT = 0.5  # similarity of two casts, from 0 to 1
TEXT_LIMIT = 0.6  # word overlap of two written texts
PHRASE_LIMIT = 0.25  # share of backstories that may contain the same 3 words
LORE_EXCESS = 2.0  # a lore may be used twice as often as the mean


def cast_similarity(a: EventFile, b: EventFile) -> float:
    """0: nothing in common, 1: the same people with the same feelings, slot by slot."""
    by_slot = {c.slot: c for c in b.characters}
    names = traits = 0.0
    for character in a.characters:
        other = by_slot[character.slot]
        names += character.name.split()[0] == other.name.split()[0]
        mine, theirs = set(character.traits), set(other.traits)
        traits += len(mine & theirs) / len(mine | theirs)
    count = len(a.characters)
    return round((names / count + traits / count + _same_feelings(a, b)) / 3, 3)


def _same_feelings(a: EventFile, b: EventFile) -> float:
    """1 minus the mean difference of affinity between the same two slots, out of 10."""
    slot_a = {c.id: c.slot for c in a.characters}
    slot_b = {c.id: c.slot for c in b.characters}
    feelings_b = {
        (slot_b[who], slot_b[about]): r.affinity
        for who, row in b.relationships.items()
        for about, r in row.items()
    }
    gaps = [
        abs(r.affinity - feelings_b.get((slot_a[who], slot_a[about]), 0)) / 10
        for who, row in a.relationships.items()
        for about, r in row.items()
    ]
    return 1 - mean(gaps) if gaps else 1.0


def _twins(a: EventFile, b: EventFile) -> bool:
    return a.twin_of == b.id or b.twin_of == a.id


def written_texts(event: EventFile) -> list[tuple[str, str]]:
    """(where, text) of everything a writer filled in."""
    texts = []
    for c in event.characters:
        fields = [("backstory", c.backstory), ("secret", c.secret or "")]
        fields += [("routine", c.routine)]
        fields += [(f"goal {i + 1}", goal) for i, goal in enumerate(c.goals)]
        for name, text in fields:
            if text and TODO not in text:
                texts.append((f"{event.id} {c.id} {name}", text))
    return texts


def text_overlap(a: str, b: str) -> float:
    """Shared meaningful words over all of them."""
    x, y = keywords(a), keywords(b)
    return len(x & y) / len(x | y) if x | y else 0.0


def phrases(text: str) -> set[str]:
    """Every run of three words, ignoring case and punctuation."""
    words = "".join(ch.lower() if ch.isalnum() else " " for ch in text).split()
    return {" ".join(words[i : i + 3]) for i in range(len(words) - 2)}


def report(events: list[EventFile]) -> tuple[list[str], list[str]]:
    """Lines to print, and the problems found."""
    lines: list[str] = []
    problems: list[str] = []
    count = len(events)

    lores = Counter(event.lore for event in events)
    lines.append(f"{count} events. Lores: {dict(lores.most_common())}")
    for lore, used in lores.items():
        if count >= 2 * len(lores) and used > LORE_EXCESS * count / len(lores):
            problems.append(f"lore {lore} is used {used} times out of {count}")

    names = Counter(c.name.split()[0] for e in events for c in e.characters)
    lines.append(
        f"First names: {len(names)} different for {sum(names.values())} characters; "
        f"most used: {', '.join(f'{n} {k}' for n, k in names.most_common(5))}"
    )
    traits = Counter(t for e in events for c in e.characters for t in c.traits)
    lines.append(
        f"Traits: {len(traits)} different; most used: "
        f"{', '.join(f'{t} {k}' for t, k in traits.most_common(5))}; "
        f"least used: {', '.join(f'{t} {k}' for t, k in traits.most_common()[-3:])}"
    )
    strong = [
        abs(r.affinity) >= 3
        for e in events
        for row in e.relationships.values()
        for r in row.values()
    ]
    lines.append(f"Strong links: {sum(strong) / len(strong):.0%} of all directed pairs")

    pairs = sorted(
        (
            (cast_similarity(a, b), a.id, b.id)
            for a, b in combinations(events, 2)
            if not _twins(a, b)
        ),
        reverse=True,
    )
    if pairs:
        lines.append(
            f"Cast similarity: mean {mean(p[0] for p in pairs):.2f}, "
            f"most alike: {', '.join(f'{a}/{b} {s:.2f}' for s, a, b in pairs[:3])}"
        )
    for similarity, a, b in pairs:
        if similarity > CAST_LIMIT:
            problems.append(f"casts of {a} and {b} are too alike ({similarity:.2f})")

    # Twins share their people on purpose: only one of them counts.
    kept = [e for e in events if e.twin_of not in {other.id for other in events}]
    texts = [item for event in kept for item in written_texts(event)]
    if not texts:
        lines.append("Written texts: none yet (drafts)")
        return lines, problems
    lines.append(f"Written texts: {len(texts)}")
    for (where_a, a), (where_b, b) in combinations(texts, 2):
        overlap = text_overlap(a, b)
        if overlap > TEXT_LIMIT:
            problems.append(f"{where_a} ~ {where_b} ({overlap:.2f}): {a!r} / {b!r}")
    backstories = [text for where, text in texts if where.endswith("backstory")]
    common = Counter(p for text in backstories for p in phrases(text))
    habits = [
        (phrase, used)
        for phrase, used in common.most_common(20)
        if len(backstories) >= 8 and used > PHRASE_LIMIT * len(backstories)
    ]
    for phrase, used in habits:
        problems.append(f'"{phrase}" is in {used} of {len(backstories)} backstories')
    return lines, problems


def main(argv: list[str] | None = None) -> None:
    """Print the report of the given event files."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("events", type=Path, nargs="+")
    parser.add_argument("--show", type=int, default=20, help="warnings printed")
    args = parser.parse_args(argv)
    events = [load_event(path) for path in args.events]
    unique = {event.id: event for event in events}
    lines, problems = report(list(unique.values()))
    print("\n".join(lines))
    for problem in problems[: args.show]:
        print(f"WARN {problem}")
    if len(problems) > args.show:
        print(f"... and {len(problems) - args.show} more (--show)")
    if problems:
        sys.exit(1)
    print("Diverse enough.")


if __name__ == "__main__":
    main()
