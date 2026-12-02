"""Rules that turn two character cards into a relationship."""

from pydantic import Field

from village.models.base import Content


class TraitRule(Content):
    """How someone with trait `who` tends to feel toward someone with `toward`."""

    who: str
    toward: str
    score: int = Field(ge=-5, le=5)
    note: str  # template note; {name} is the other person


class RoleRule(Content):
    """What a role implies about the relationships of whoever holds it."""

    role: str
    knows_everyone: bool = False  # no neutral pair, in either direction
    max_strong: int | None = None
    acquaintance_note: str | None = None  # replaces the note of neutral pairs


class DefaultNotes(Content):
    """Template notes for pairs that no trait rule explains."""

    strong_positive: list[str]
    mild_positive: list[str]
    neutral: str
    mild_negative: list[str]
    strong_negative: list[str]


class RelationshipRules(Content):
    """The content of relationship_rules.yaml."""

    base_strong_links: int
    strong_links_per_sociability: int
    noise: float = Field(ge=0)  # standard deviation
    story_from: int = Field(default=4, ge=1, le=5)  # |affinity| whose note is a TODO
    traits: list[TraitRule]
    strong_pairs: list[tuple[str, str]]  # pairs of roles
    roles: list[RoleRule]
    notes: DefaultNotes
