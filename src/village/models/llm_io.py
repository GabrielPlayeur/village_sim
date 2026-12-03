"""Schemas of the LLM outputs, and their JSON Schema export."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Task = Literal["decide", "speak", "reflect", "summarize", "narrate"]
# Interviews are not part of the simulation, nor of the training data.
CallTask = Literal["decide", "speak", "reflect", "summarize", "narrate", "interview"]
DayPeriod = Literal["morning", "afternoon", "evening"]
ActionType = Literal["continue", "go_to", "talk_to", "do_task"]
TaskKind = Literal["work", "craft", "leisure", "expression", "rest"]
Emotion = Literal[
    "neutral", "happy", "angry", "afraid", "sad", "curious", "suspicious", "amused"
]


class Action(BaseModel):
    """A flat action: unused fields are null."""

    type: ActionType
    target: str | None = None
    location: str | None = None
    topic: str | None = None
    task: str | None = None
    task_kind: TaskKind | None = None
    duration: int | None = None
    intention_id: str | None = None
    # go_to and do_task: people here asked to come along or join in; they may refuse.
    companions: list[str] = []
    # do_task: a thing looked at closely; the narrator says what is found, for good.
    examine: str | None = None


class Proposal(BaseModel):
    """Something to do together right after a conversation, proposed in it."""

    type: Literal["go_to", "do_task"]
    location: str | None = None
    task: str | None = None
    task_kind: TaskKind | None = None
    duration: int | None = None


class DecideOutput(BaseModel):
    """Output of the `decide` task."""

    reason: str
    action: Action


class SpeakOutput(BaseModel):
    """Output of the `speak` task."""

    utterance: str
    emotion: Emotion
    whisper: bool
    because_memory_ids: list[str] = []  # what the line passes on, if anything
    end_conversation: bool
    propose: Proposal | None = None  # to do together once the conversation is over
    # The answer to the other one's proposal: true only to go or do it together.
    come_along: bool | None = None


class OpinionUpdate(BaseModel):
    """A changed opinion about one NPC."""

    npc: str
    note: str
    affinity: int


class IntentionUpdate(BaseModel):
    """A new or continued intention."""

    text: str
    continues: str | None = None
    because_memory_ids: list[str]


class PlanItem(BaseModel):
    """One slot of tomorrow's plan. `with` is a Python keyword, hence the alias."""

    model_config = ConfigDict(populate_by_name=True)

    time_of_day: DayPeriod
    location: str
    activity: str
    with_npc: str | None = Field(default=None, alias="with")
    intention_id: str | None = None


class ReflectOutput(BaseModel):
    """Output of the `reflect` task. Array limits are enforced in code."""

    opinions: list[OpinionUpdate]
    intentions: list[IntentionUpdate]
    plan: list[PlanItem]


class SummarizeOutput(BaseModel):
    """Output of the `summarize` task: what both people remember of a conversation."""

    summary: str


class NarrateOutput(BaseModel):
    """Output of the `narrate` task: what a close look at a thing shows, now true."""

    finding: str


class InterviewOutput(BaseModel):
    """Output of the `interview` task."""

    answer: str
    emotion: Emotion
    because_memory_ids: list[str]


OUTPUT_MODELS: dict[str, type[BaseModel]] = {
    "decide": DecideOutput,
    "speak": SpeakOutput,
    "reflect": ReflectOutput,
    "summarize": SummarizeOutput,
    "narrate": NarrateOutput,
    "interview": InterviewOutput,
}

# Used when a model fails twice: harmless, and never mistaken for a real choice
# because the call is flagged invalid in the call log.
FALLBACKS: dict[str, BaseModel] = {
    "decide": DecideOutput(
        reason="(fallback)",
        action=Action(type="do_task", task="resting", task_kind="rest", duration=1),
    ),
    "speak": SpeakOutput(
        utterance="Hm. I must be going.",
        emotion="neutral",
        whisper=False,
        end_conversation=True,
    ),
    "reflect": ReflectOutput(opinions=[], intentions=[], plan=[]),
    # Empty: the engine then keeps the conversation word for word.
    "summarize": SummarizeOutput(summary=""),
    # Empty: nothing clear is found, and the thing can be examined again.
    "narrate": NarrateOutput(finding=""),
    "interview": InterviewOutput(
        answer="(no answer)", emotion="neutral", because_memory_ids=[]
    ),
}


def output_schema(task: str) -> dict[str, Any]:
    """JSON Schema of a task, in the strict form constrained decoding expects.

    Parsing is lenient (a missing nullable field means null), but the schema asks
    for every field so that constrained outputs always have the same shape.
    """
    schema = OUTPUT_MODELS[task].model_json_schema()
    definitions = schema.pop("$defs", {})
    return _strict(schema, definitions)


def _strict(node: Any, definitions: dict[str, Any]) -> Any:
    """Inline references, require all properties and drop titles and defaults."""
    if isinstance(node, list):
        return [_strict(child, definitions) for child in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        return _strict(definitions[node["$ref"].split("/")[-1]], definitions)
    if "properties" in node:
        return {
            "type": "object",
            "properties": {
                name: _strict(child, definitions)
                for name, child in node["properties"].items()
            },
            "required": list(node["properties"]),
            "additionalProperties": False,
        }
    hidden = ("title", "default", "description")
    return {k: _strict(v, definitions) for k, v in node.items() if k not in hidden}
