"""Build the relationship graph of a village from its character cards.

Links are directed, so that the number of strong links of every NPC can follow its
sociability exactly. Someone who is the object of a strong feeling always has at least a
mild one in return.
"""

import random
from dataclasses import dataclass, field

from village.models.event import TODO
from village.models.rules import RelationshipRules, RoleRule, TraitRule
from village.models.village import Character, Relationship

STRONG = 3  # smallest affinity, in absolute value, of a strong link
MILD = 2  # largest one of a mild link
MAX = 5


@dataclass
class _Graph:
    """Work in progress. Keys of `scores` and `affinity` are (who, about whom)."""

    cast: list[Character]
    rules: RelationshipRules
    rng: random.Random
    scores: dict[tuple[str, str], float] = field(default_factory=dict)
    affinity: dict[tuple[str, str], int] = field(default_factory=dict)

    def others(self, card: Character) -> list[Character]:
        return [other for other in self.cast if other.id != card.id]


def build_relationships(
    cast: list[Character], rules: RelationshipRules, seed: int
) -> dict[str, dict[str, Relationship]]:
    """A relationship for every directed pair, with template notes."""
    graph = _Graph(cast, rules, random.Random(f"{seed}|relationships"))
    for card in cast:
        for other in graph.others(card):
            score = sum(rule.score for rule in matching_rules(card, other, rules))
            noise = graph.rng.gauss(0, rules.noise)
            graph.scores[card.id, other.id] = score + noise
    for card in cast:
        _add_strong_links(graph, card)
    _add_mild_links(graph)
    return {
        card.id: {
            other.id: _relationship(graph, card, other) for other in graph.others(card)
        }
        for card in cast
    }


def strong_link_count(card: Character, cast_size: int, rules: RelationshipRules) -> int:
    """How many strong links this character has in a cast of this size."""
    # Not round(): it rounds halves to the nearest even number.
    extra = int(card.sociability * rules.strong_links_per_sociability + 0.5)
    wanted = rules.base_strong_links + extra
    limit = _role_rule(card, rules).max_strong
    if limit is not None:
        wanted = min(wanted, limit)
    return min(wanted, cast_size - 1)


def matching_rules(
    card: Character, other: Character, rules: RelationshipRules
) -> list[TraitRule]:
    """Trait rules that apply to what `card` feels about `other`."""
    return [
        rule
        for rule in rules.traits
        if rule.who in card.traits and rule.toward in other.traits
    ]


def _add_strong_links(graph: _Graph, card: Character) -> None:
    """The role priors first, then whoever the character feels most about."""

    others = sorted(graph.others(card), key=lambda o: -abs(graph.scores[card.id, o.id]))
    forced = [o for o in others if _is_strong_pair(card, o, graph.rules)]
    free = [o for o in others if o not in forced]
    count = strong_link_count(card, len(graph.cast), graph.rules)
    for other in forced + free[: max(0, count - len(forced))]:
        score = graph.scores[card.id, other.id]
        strength = max(STRONG, min(MAX, round(abs(score))))
        graph.affinity[card.id, other.id] = strength if score >= 0 else -strength


def _add_mild_links(graph: _Graph) -> None:
    """A strong feeling never goes unnoticed, and some roles know everybody."""
    strong = dict(graph.affinity)
    for card in graph.cast:
        for other in graph.others(card):
            pair = (card.id, other.id)
            if pair in strong:
                continue
            returned = strong.get((other.id, card.id))
            if returned is not None:
                sign = 1 if returned > 0 else -1
            elif _know_each_other(card, other, graph.rules):
                sign = 1 if graph.scores[pair] >= 0 else -1
            else:
                sign = 0
            graph.affinity[pair] = sign * graph.rng.randint(1, MILD)


def _relationship(graph: _Graph, card: Character, other: Character) -> Relationship:
    """Strong feelings need a story: their template only hints at it."""
    affinity = graph.affinity[card.id, other.id]
    note = _note(graph, card, other, affinity)
    if abs(affinity) >= graph.rules.story_from:
        note = f"{TODO} (hint: {note})"
    return Relationship(affinity=affinity, note=note)


def _note(graph: _Graph, card: Character, other: Character, affinity: int) -> str:
    """The note of the strongest trait rule that agrees with the affinity."""
    rules, notes = graph.rules, graph.rules.notes
    reasons = [
        rule for rule in matching_rules(card, other, rules) if rule.score * affinity > 0
    ]
    if reasons:
        template = max(reasons, key=lambda rule: abs(rule.score)).note
    elif affinity == 0:
        template = (
            _role_rule(card, rules).acquaintance_note
            or _role_rule(other, rules).acquaintance_note
            or notes.neutral
        )
    elif affinity > 0:
        options = notes.strong_positive if affinity >= STRONG else notes.mild_positive
        template = graph.rng.choice(options)
    else:
        options = notes.strong_negative if affinity <= -STRONG else notes.mild_negative
        template = graph.rng.choice(options)
    return template.format(name=other.name)


def _is_strong_pair(a: Character, b: Character, rules: RelationshipRules) -> bool:
    return any({a.role, b.role} == set(pair) for pair in rules.strong_pairs)


def _know_each_other(a: Character, b: Character, rules: RelationshipRules) -> bool:
    return _role_rule(a, rules).knows_everyone or _role_rule(b, rules).knows_everyone


def _role_rule(card: Character, rules: RelationshipRules) -> RoleRule:
    found = (rule for rule in rules.roles if rule.role == card.role)
    return next(found, RoleRule(role=card.role))
