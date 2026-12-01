"""The `decide` prompt."""

from village.agents.prompts.sections import (
    card_section,
    clock_line,
    intentions_section,
    memories_section,
    named,
    named_list,
    opinions_section,
    people_section,
    situation_section,
)
from village.models.content import PromptStyle
from village.models.contexts import DecideContext
from village.models.llm_io import Action

_RULES_FULL = """\
Choose what to do next. Stay in character: act on your goals, feelings and memories.
Actions:
- continue: keep doing your current task (only if you were interrupted)
- go_to: walk to a neighboring place (set location)
- talk_to: start a conversation with someone here (set target, and topic: what you want to \
talk about)
- do_task: do something for a while, anywhere (set task, task_kind and duration)
  task: what you do, at most 12 words, starting with an -ing verb: "baking a honey cake"
  task_kind: work (your job), craft (making or repairing something), leisure, expression \
(singing, praying, carving...) or rest
  duration: 1 to 8 hours
Set intention_id to the intention this action serves, or null.
Your plan is a guide: you may deviate from it.
Use the ids in parentheses. Set the fields you do not need to null."""

_RULES_SHORT = """\
Choose your next action: continue, go_to, talk_to (with a topic) or do_task (task starting
with an -ing verb, task_kind work, craft, leisure, expression or rest, duration 1 to 8).
Use the ids in parentheses, null for unused fields."""

_FORMAT = """\
Answer with JSON only:
{"reason": "<max 20 words>", "action": {"type": "...", "target": null, \
"location": null, "topic": null, "task": null, "task_kind": null, "duration": null, \
"intention_id": null}}"""


def render_decide(context: DecideContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of a decide call."""
    rules = _RULES_FULL if style == "full" else _RULES_SHORT
    system = "\n\n".join(
        [
            card_section(context.card, context.role, style),
            *situation_section(context.situation),
            rules,
            _FORMAT,
        ]
    )
    parts = [
        _situation(context),
        people_section(context.present),
        *opinions_section("People who are not here:", context.absent),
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
    work = named(context.workplace) if context.workplace else "none"
    return "\n".join(
        [
            clock_line(context.clock),
            f"You are at {named(context.location)}. {context.location_description}",
            f"From here you can go to: {named_list(context.neighbors)}",
            f"All places: {named_list(context.places)}. "
            f"Every path goes through {named(context.center)}.",
            f"Your workplace: {work}. You sleep at: {named(context.home)}.",
        ]
    )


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
    return "\n".join(["You can:", *[f"- {_describe(action)}" for action in actions]])


def _describe(action: Action) -> str:
    fields = action.model_dump(exclude={"type"}, exclude_none=True)
    if action.type == "talk_to":
        fields["topic"] = "..."
    if action.type == "do_task":
        fields = {"task": "...", "task_kind": "...", "duration": "1-8"}
    details = ", ".join(f"{name}={value}" for name, value in fields.items())
    return f"{action.type}({details})"
