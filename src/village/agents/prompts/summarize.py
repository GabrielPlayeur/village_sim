"""The `summarize` prompt: the record of a finished conversation.

Both people remember the conversation by this summary, not word for word: whole
transcripts would fill their memories, and their prompts, with talk. It needs no character
card and no memory, only the conversation.
"""

from village.models.content import PromptStyle
from village.models.contexts import SummarizeContext

_RULES_FULL = """\
You keep the records of a village. Summarize the conversation below in at most 40 words, \
in the third person and the past tense, with the names of the people.
Keep every fact, name, place, time, promise, refusal, agreement and lie. Mark what was \
whispered with (whispered). Do not interpret, judge or add anything."""

_RULES_SHORT = """\
Summarize the conversation in at most 40 words, third person, past tense. Keep every fact,
name, place, time, promise, refusal, agreement and lie; mark whispers with (whispered)."""

_FORMAT = """\
Answer with JSON only:
{"summary": "..."}"""


def render_summarize(context: SummarizeContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of a summarize call."""
    rules = _RULES_FULL if style == "full" else _RULES_SHORT
    lines = [
        f"{line.speaker}{' (whispering)' if line.whisper else ''}: {line.text}"
        for line in context.lines
    ]
    setting = (
        f"Day {context.clock.day}, at {context.location.name}. "
        f"{context.initiator.name} came to talk with {context.target.name} "
        f"about: {context.topic}"
    )
    user = "\n".join([setting, "", *lines])
    return f"{rules}\n\n{_FORMAT}", user
