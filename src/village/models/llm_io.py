"""Schemas of the LLM outputs, and their JSON Schema export."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Task = Literal["decide", "speak", "reflect"]
DayPeriod = Literal["morning", "afternoon", "evening"]
ActionType = Literal[
    "continue",
    "go_to",
    "talk_to",
    "work",
    "give_item",
    "rest",
    "propose_gathering",
    "confront",
]
Emotion = Literal[
    "neutral", "happy", "angry", "afraid", "sad", "curious", "suspicious", "amused"
]


class Action(BaseModel):
    """A flat action: unused fields are null."""

    type: ActionType
    target: str | None = None
    location: str | None = None
    item: str | None = None
    duration: int | None = None
    intention_id: str | None = None
    when_day: int | None = None  # 0 = today
    when_time: DayPeriod | None = None
    purpose: str | None = None  # of a gathering, or topic of a confrontation


class DecideOutput(BaseModel):
    """Output of the `decide` task."""

    reason: str
    action: Action


class SpeakOutput(BaseModel):
    """Output of the `speak` task."""

    utterance: str
    emotion: Emotion
    mentions_rumor: str | None = None
    mentions_gathering: str | None = None
    end_conversation: bool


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


OUTPUT_MODELS: dict[str, type[BaseModel]] = {
    "decide": DecideOutput,
    "speak": SpeakOutput,
    "reflect": ReflectOutput,
}

# Used when a model fails twice: harmless, and never mistaken for a real choice
# because the call is flagged invalid in the call log.
FALLBACKS: dict[str, BaseModel] = {
    "decide": DecideOutput(reason="(fallback)", action=Action(type="rest", duration=1)),
    "speak": SpeakOutput(
        utterance="Hm. I must be going.", emotion="neutral", end_conversation=True
    ),
    "reflect": ReflectOutput(opinions=[], intentions=[], plan=[]),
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
