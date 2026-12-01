"""Where an intention or action comes from."""

from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel

Bucket = Literal["seeded", "exposed", "emergent"]


class Provenance(BaseModel):
    """Seeds behind something: the starting facts it comes from.

    seed_ids: traced causes (cited memories, the intention served, the trigger).
    exposed_seed_ids: seeds that were only visible in the prompt. A model that forgets
    to cite its sources lands here instead of looking falsely emergent.
    """

    seed_ids: list[str] = []
    exposed_seed_ids: list[str] = []

    @property
    def bucket(self) -> Bucket:
        """The three-way classification used in the metrics."""
        return bucket_of(self.seed_ids, self.exposed_seed_ids)


def bucket_of(seed_ids: list[str], exposed_seed_ids: list[str]) -> Bucket:
    """Seeded if a seed is a traced cause, exposed if one was merely visible."""
    if seed_ids:
        return "seeded"
    return "exposed" if exposed_seed_ids else "emergent"


def merge(*groups: Iterable[str]) -> list[str]:
    """Union in a stable order."""
    return sorted({seed for group in groups for seed in group})


def provenance(causes: Iterable[str], visible: Iterable[str]) -> Provenance:
    """Seeds that are already causes are not repeated as mere exposure."""
    seeds = merge(causes)
    exposed = [seed for seed in merge(visible) if seed not in seeds]
    return Provenance(seed_ids=seeds, exposed_seed_ids=exposed)
