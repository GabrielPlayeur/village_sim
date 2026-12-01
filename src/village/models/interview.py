"""Questions asked to the NPCs of a run, and their answers."""

from typing import Literal

from pydantic import Field

from village.models.base import Content
from village.models.llm_io import Emotion

Phase = Literal["start", "end"]


class Question(Content):
    """One question. `about` is the slot of the person it is about, if any."""

    id: str = Field(pattern=r"^\w+$")
    text: str = Field(min_length=1)
    about: str | None = None


class Answer(Content):
    """One line of answers.jsonl."""

    phase: Phase
    npc: str
    question_id: str
    question: str
    answer: str
    emotion: Emotion
    because_memory_ids: list[str]  # only those that were in the prompt
    dropped: dict[str, int]
    seed_ids: list[str]  # facts behind the cited memories
    exposed_seed_ids: list[str]  # facts that were only visible
    valid: bool  # False: the model gave no usable answer
    call_id: str
