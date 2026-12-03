"""Prompt contexts: everything needed to render a prompt.

They are stored in the call log, so any logged call can be re-rendered later in
another style without re-running the simulation.
"""

from pydantic import BaseModel

from village.models.activity import Activity, DaySoFar, Trigger
from village.models.llm_io import Action
from village.models.memory import MemoryEntry
from village.models.social import Intention, PlanSlot
from village.models.village import Character, Role


class ClockView(BaseModel):
    """The current time, as shown to an NPC."""

    tick: int
    day: int
    time_of_day: str
    hour: int | None = None  # None in logs written before it existed


class Named(BaseModel):
    """An id with its display name."""

    id: str
    name: str


class PersonView(Named):
    """Another NPC as seen by the one being prompted."""

    role: str
    affinity: int
    note: str
    doing: str | None = None  # what they are busy with, for people present
    last_seen: str | None = None  # where they were last seen, for people absent


class Line(BaseModel):
    """One line of a conversation."""

    speaker: str
    text: str


class SaidLine(Line):
    """A line as the record of a conversation keeps it."""

    whisper: bool = False


class DecideContext(BaseModel):
    """Input of a `decide` prompt."""

    clock: ClockView
    situation: str
    card: Character
    role: Role
    location: Named
    location_description: str
    workplace: Named | None
    home: Named
    center: Named
    places: list[Named]
    present: list[PersonView]
    absent: list[PersonView]  # only those the NPC has an opinion about
    memories: list[MemoryEntry]
    activity: Activity | None
    activity_remaining: int
    triggers: list[Trigger]
    intentions: list[Intention]
    plan_slot: PlanSlot | None
    legal_actions: list[Action]
    today: DaySoFar | None = None  # None in logs written before it existed


class SpeakContext(BaseModel):
    """Input of a `speak` prompt."""

    clock: ClockView
    situation: str
    card: Character
    role: Role
    location: Named
    partner: PersonView | None  # None: one line said aloud to everyone here
    bystanders: list[Named]  # who can hear, unless the line is whispered
    others: list[PersonView]  # only those the NPC has an opinion about
    transcript: list[Line]
    turns_left: int  # including this one
    topic: str | None  # what the initiator came for, on their first line only
    memories: list[MemoryEntry]
    intentions: list[Intention]
    places: list[Named] = []  # where one may propose to go together
    proposal: str | None = None  # what the other one just proposed, to answer
    audience: list[Named] = []  # who hears a line said to everyone


class ReflectContext(BaseModel):
    """Input of a `reflect` prompt."""

    clock: ClockView
    situation: str
    card: Character
    role: Role
    memories: list[MemoryEntry]  # everything since the last reflection
    people: list[PersonView]
    intentions: list[Intention]
    locations: list[Named]


class InterviewContext(BaseModel):
    """Input of an `interview` prompt."""

    clock: ClockView
    situation: str
    card: Character
    role: Role
    people: list[PersonView]
    memories: list[MemoryEntry]  # those that matter for the question
    intentions: list[Intention]
    plan: list[PlanSlot]
    question: str


class SummarizeContext(BaseModel):
    """Input of a `summarize` prompt: a finished conversation, and nothing else."""

    clock: ClockView
    conversation_id: str
    location: Named
    initiator: Named
    target: Named
    topic: str
    lines: list[SaidLine]


class NarrateContext(BaseModel):
    """Input of a `narrate` prompt: a thing looked at closely, and what is true. No
    memory and no opinion of the one who looks: the truth must not lean on suspicions."""

    clock: ClockView
    location: Named
    examiner: Named
    companions: list[Named]
    task: str
    thing: str
    situation: str
    facts: list[str]  # the true starting facts, secret ones included
    findings: list[str]  # earlier findings, all true: never contradict them
    records: list[str]  # summaries of recent conversations about the thing


Context = (
    DecideContext
    | SpeakContext
    | ReflectContext
    | SummarizeContext
    | NarrateContext
    | InterviewContext
)

CONTEXT_MODELS: dict[str, type[BaseModel]] = {
    "decide": DecideContext,
    "speak": SpeakContext,
    "reflect": ReflectContext,
    "summarize": SummarizeContext,
    "narrate": NarrateContext,
    "interview": InterviewContext,
}
