"""Close looks at things: the narrator says once what a thing shows, and it stays true.

A do_task with `examine` set (reading the ledger, opening the sack) asks the narrator
(agents/prompts/narrate.py) what is found, the hour the task begins. The finding is kept
by thing: a second look at the same thing shows the same, without a call. The one who
looks and everyone awake there remember it; what they then tell others is up to them.
"""

import re

from village.agents.contexts import narrate_context
from village.models.contexts import NarrateContext
from village.models.llm_io import Action
from village.sim.perception import remember, witness
from village.sim.simulation import Simulation

# Below the interruption level, like a line said to everyone: a whole room must not
# turn at once. High enough to be recalled in the next prompts.
FINDING_IMPORTANCE = 6
MAX_RECORDS = 5


def thing_key(thing: str) -> str:
    """The same thing however it is written: "The Ledger." and "the ledger"."""
    words = re.sub(r"[^\w' ]+", " ", thing.lower()).split()
    return " ".join(words[1:] if words[:1] == ["the"] else words)


async def examine_things(sim: Simulation) -> None:
    """Say what the things examined this tick show, and let those present know."""
    pending, sim.examinations = sim.examinations, []
    asked: dict[str, tuple[str, Action]] = {}
    for npc_id, action in pending:
        key = thing_key(action.examine or "")
        if key and key not in sim.state.findings:
            asked.setdefault(key, (npc_id, action))
    contexts = [_context(sim, npc_id, action) for npc_id, action in asked.values()]
    results = await sim.controller.narrate(contexts) if contexts else []
    call_ids = {}
    for key, result in zip(asked, results):
        finding = result.output.finding.strip() if result.valid else ""
        if finding:
            sim.state.findings[key] = finding
            call_ids[key] = result.call_id
    for npc_id, action in pending:
        key = thing_key(action.examine or "")
        if key:
            _tell(sim, npc_id, action, key, call_ids.get(key))


def _context(sim: Simulation, npc_id: str, action: Action) -> NarrateContext:
    return narrate_context(
        sim.state,
        sim.state.npcs[npc_id],
        action,
        facts=[fact.text for fact in sim.config.scenario.facts],
        findings=[f"{key}: {text}" for key, text in sim.state.findings.items()],
        records=_records(sim, thing_key(action.examine or "")),
    )


def _records(sim: Simulation, key: str) -> list[str]:
    """The last conversation summaries that name the thing, so the narrator knows what
    the villagers made of it. Summaries are neutral records, not anyone's memory.

    shortcut: matches the last word of the thing ("ledger"), misses synonyms; upgrade to
    embeddings if findings ignore what was said."""
    head = key.split()[-1]
    found = [
        event.payload["summary"]
        for event in sim.events.events
        if event.type == "conversation_ended"
        and event.payload.get("summary")
        and head in event.payload["summary"].lower()
    ]
    return found[-MAX_RECORDS:]


def _tell(
    sim: Simulation, npc_id: str, action: Action, key: str, call_id: str | None
) -> None:
    """The one who looks, and everyone awake there, remember the finding."""
    npc, thing = sim.state.npcs[npc_id], action.examine or ""
    finding = sim.state.findings.get(key)
    seeds = list(sim.facts)  # kept only if the finding speaks of the fact
    shown = finding or "nothing clear."
    remember(
        sim,
        npc,
        "finding" if finding else "own_action",
        f"I examined {thing}: {shown}",
        npc.id,
        FINDING_IMPORTANCE,
        seed_ids=seeds,
    )
    seen = []
    if finding:
        seen = witness(
            sim,
            npc.location,
            f"{npc.name} examined {thing}: {finding}",
            npc.id,
            (npc.id,),
            FINDING_IMPORTANCE,
            kind="finding",
            seed_ids=seeds,
        )
    sim.events.emit(
        sim.tick,
        "examined",
        [npc.id, *seen],
        thing=thing,
        key=key,
        finding=finding,
        call_id=call_id,  # None: known before, or nothing found
    )
