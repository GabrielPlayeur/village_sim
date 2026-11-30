"""The `decide` prompt."""

from village.agents.prompts.sections import (
    card_section,
    clock_line,
    gathering_lines,
    intentions_section,
    memories_section,
    named,
    named_list,
    people_section,
)
from village.models.content import PromptStyle
from village.models.contexts import DecideContext
from village.models.llm_io import Action

_RULES_FULL = """\
Choose what to do next. Stay in character: act on your goals, feelings and memories.
Actions:
- continue: keep doing your current activity (only if you were interrupted)
- go_to: walk to a neighboring place (set location)
- talk_to: start a conversation with someone here (set target)
- work: do your job, only at your workplace (set duration, 1-8 hours)
- give_item: give something you own to someone here (set item and target)
- rest: take a break (set duration, 1-8 hours)
- propose_gathering: plan to host a gathering, then tell people about it (set location, \
when_day: 0 today, 1 tomorrow, 2 the day after, when_time: morning, afternoon or evening, \
and purpose)
- confront: have a tense talk with someone here (set target and purpose)
Set intention_id to the intention this action serves, or null.
Your plan is a guide: you may deviate from it.
Use the ids in parentheses. Set the fields you do not need to null."""

_RULES_SHORT = """\
Choose your next action: continue, go_to, talk_to, work, give_item, rest,
propose_gathering or confront.
Use the ids in parentheses, null for unused fields."""

_FORMAT = """\
Answer with JSON only:
{"reason": "<max 20 words>", "action": {"type": "...", "target": null, \
"location": null, "item": null, "duration": null, "intention_id": null, \
"when_day": null, "when_time": null, "purpose": null}}"""


def render_decide(context: DecideContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of a decide call."""
    rules = _RULES_FULL if style == "full" else _RULES_SHORT
    system = "\n\n".join([card_section(context.card, style), rules, _FORMAT])
    parts = [
        _situation(context),
        people_section(context.present),
        memories_section(context.memories, context.clock),
        _intentions_and_plan(context),
        _why_now(context),
    ]
    # Only the teacher's style lists legal actions: the student must learn the rules.
    if style == "full":
        parts.append(_legal_actions(context.legal_actions))
    parts.append("What do you do?")
    return system, "\n\n".join(parts)


def _situation(context: DecideContext) -> str:
    return "\n".join(
        [
            clock_line(context.clock),
            f"You are at {named(context.location)}. {context.location_description}",
            f"Neighboring places: {named_list(context.neighbors)}",
            f"All places: {named_list(context.places)}",
            f"Your workplace: {named(context.workplace)}",
            f"You carry: {named_list(context.inventory)}",
            f"Lying here: {named_list(context.items_here)}",
        ]
    )


def _intentions_and_plan(context: DecideContext) -> str:
    lines = [intentions_section(context.intentions)]
    if context.plan_slot is not None:
        slot = context.plan_slot
        company = f" with {slot.with_npc}" if slot.with_npc else ""
        lines.append(f"Your plan now: {slot.activity}{company}, at {slot.location}.")
    lines += gathering_lines(context.gatherings, context.clock)
    for hint in context.next_steps:
        lines.append(f"To reach {named(hint.goal)}, go to {named(hint.step)} next.")
    return "\n".join(lines)


def _why_now(context: DecideContext) -> str:
    reasons = " ".join(trigger.detail for trigger in context.triggers)
    if context.activity is None:
        return f"Why you decide now: {reasons}"
    return (
        f"You were interrupted: {reasons}\n"
        f"Current activity: {context.activity.type}, "
        f"{context.activity_remaining}h left. You may continue it."
    )


def _legal_actions(actions: list[Action]) -> str:
    return "\n".join(["You can:", *[f"- {_describe(action)}" for action in actions]])


def _describe(action: Action) -> str:
    fields = action.model_dump(exclude={"type"}, exclude_none=True)
    if action.type in ("work", "rest"):
        fields["duration"] = "1-8"
    if action.type == "propose_gathering":
        fields |= {"location": "any place", "when_day": "0-2", "when_time": "..."}
    if action.type in ("propose_gathering", "confront"):
        fields["purpose"] = "..."
    details = ", ".join(f"{name}={value}" for name, value in fields.items())
    return f"{action.type}({details})"
