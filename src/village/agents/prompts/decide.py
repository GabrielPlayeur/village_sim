"""The `decide` prompt."""

from village.agents.prompts.sections import (
    card_section,
    clock_line,
    day_line,
    intentions_section,
    memories_section,
    named,
    named_list,
    opinions_section,
    people_section,
    places_section,
    situation_section,
    system_prompt,
)
from village.models.content import PromptStyle
from village.models.contexts import DecideContext
from village.models.llm_io import Action

_RULES_FULL = """\
Choose what to do next. Stay in character: act on your goals, feelings and memories.
Actions:
- continue: keep doing your current task (only if you were interrupted)
- go_to: walk to any place (set location), or straight to someone who is not here (set \
target): you find them where they are now. You are there within the hour
- talk_to: start a conversation with someone here (set target, and topic: what you want \
to talk about, in a few words). target "everyone": say one thing aloud to all who are here \
at once (news, a confession, an accusation, a question to all)
- do_task: do something for a while, anywhere (set task, task_kind and duration)
  task: at most 12 words, starting with an -ing verb: "baking a honey cake"
  task_kind: work (your job), craft (making or repairing), leisure, expression (singing, \
praying, carving...) or rest
  duration: 1 to 8 hours
  examine: to look closely at a thing (read a letter, open a sack, search a cart), name \
it here: you will find out what it truly shows, and so will everyone here. Else null
companions (go_to and do_task): ids of people here you ask to come along or join in; \
each one is asked and may refuse. [] to go or do it alone.
intention_id: the intention this action serves, or null. Your plan is only a guide.
Use the ids in parentheses, and null for the fields you do not need."""

_RULES_SHORT = """\
Choose your next action: continue, go_to (a location, or a target: someone not here),
talk_to (with a short topic; target "everyone" to speak to all here) or do_task (task
starting with an -ing verb, task_kind work, craft, leisure, expression or rest, duration 1 to 8;
examine: a thing to look closely at, to learn what it truly shows).
For go_to and do_task, companions: people here you ask to do it with you ([] if alone).
Use the ids in parentheses, null for unused fields."""

_FORMAT = """\
Answer with JSON only:
{"reason": "<max 20 words>", "action": {"type": "...", "target": null, \
"location": null, "topic": null, "task": null, "task_kind": null, "duration": null, \
"intention_id": null, "companions": [], "examine": null}}"""


def render_decide(context: DecideContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of a decide call."""
    work = named(context.workplace) if context.workplace else "none"
    system = system_prompt(
        _RULES_FULL if style == "full" else _RULES_SHORT,
        _FORMAT,
        places_section(context.places, context.center),
        situation_section(context.situation),
        card_section(context.card, context.role, style)
        + f"\nYour workplace: {work}. You sleep at: {named(context.home)}.",
    )
    parts = [
        _intentions_and_plan(context),
        *opinions_section("People who are not here:", context.absent),
        memories_section(context.memories, context.clock),
        _now(context, style),
        people_section(context.present),
        _why_now(context),
    ]
    # Only the teacher's style lists legal actions: the student must learn the rules.
    if style == "full":
        parts.append(_legal_actions(context.legal_actions))
    parts.append("What do you do?")
    return system, "\n\n".join(parts)


def _now(context: DecideContext, style: PromptStyle) -> str:
    lines = [
        clock_line(context.clock),
        f"You are at {named(context.location)}. {context.location_description}",
    ]
    if context.today is not None:
        lines.append(day_line(context.today))
    # The full style lists the legal moves, places included.
    if style == "short":
        others = [p for p in context.places if p.id != context.location.id]
        lines.append(f"You can go to: {named_list(others)}")
    return "\n".join(lines)


def _intentions_and_plan(context: DecideContext) -> str:
    lines = [intentions_section(context.intentions)]
    if context.plan_slot is not None:
        slot = context.plan_slot
        company = f" with {slot.with_npc}" if slot.with_npc else ""
        lines.append(f"Your plan now: {slot.activity}{company}, at {slot.location}.")
    return "\n".join(lines)


def _why_now(context: DecideContext) -> str:
    reasons = " ".join(trigger.detail for trigger in context.triggers)
    if context.activity is None:
        return f"Why you decide now: {reasons}"
    return (
        f"You were interrupted: {reasons}\n"
        f"Current activity: {context.activity.label}, "
        f"{context.activity_remaining}h left. You may continue it."
    )


def _legal_actions(actions: list[Action]) -> str:
    """One line per action type, with the ids it accepts."""
    lines = []
    for kind in dict.fromkeys(action.type for action in actions):
        same = [action for action in actions if action.type == kind]
        if kind == "go_to":
            places = ", ".join(a.location for a in same if a.location)
            line = f"- go_to, location: {places}"
            people = [a.target for a in same if a.target]
            if people:
                line += f"; or target: {', '.join(people)}"
            company = [c for a in same for c in a.companions]
            if company:
                line += f"; companions: {', '.join(company)}"
            lines.append(line)
        elif kind == "talk_to":
            targets = ", ".join(a.target or "" for a in same)
            lines.append(f"- talk_to, target: {targets} (with a topic)")
        elif kind == "do_task":
            line = "- do_task (task, task_kind, duration 1-8, examine or null)"
            company = [c for a in same for c in a.companions]
            if company:
                line += f"; companions: {', '.join(company)}"
            lines.append(line)
        else:
            lines.append(f"- {kind}")
    return "\n".join(["You can:", *lines])
