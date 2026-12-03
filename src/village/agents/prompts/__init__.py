"""Prompt rendering: a pure function of (task, context, style)."""

from village.agents.prompts.decide import render_decide
from village.agents.prompts.interview import render_interview
from village.agents.prompts.narrate import render_narrate
from village.agents.prompts.reflect import render_reflect
from village.agents.prompts.speak import render_speak
from village.agents.prompts.summarize import render_summarize
from village.models.content import PromptStyle
from village.models.contexts import Context
from village.models.records import Message

_RENDERERS = {
    "decide": render_decide,
    "speak": render_speak,
    "reflect": render_reflect,
    "summarize": render_summarize,
    "narrate": render_narrate,
    "interview": render_interview,
}


def render(task: str, context: Context, style: PromptStyle) -> list[Message]:
    """Build the chat messages of a call. Same inputs always give the same prompt."""
    system, user = _RENDERERS[task](context, style)
    return [Message(role="system", content=system), Message(role="user", content=user)]
