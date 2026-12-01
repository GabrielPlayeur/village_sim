"""Ask every question to every NPC, at the start and at the end of the run."""

from collections import Counter

from village.agents.contexts import interview_context
from village.agents.prompts import render
from village.agents.provenance import of_answer
from village.llm.caller import CallResult, LLMCaller
from village.llm.client import LLMRequest
from village.models.content import ResolvedConfig
from village.models.contexts import InterviewContext
from village.models.interview import Answer, Phase, Question
from village.models.llm_io import InterviewOutput, output_schema
from village.world.state import NpcState, WorldState


async def ask_all(
    config: ResolvedConfig,
    states: dict[Phase, WorldState],
    questions: list[Question],
    caller: LLMCaller,
) -> list[Answer]:
    """One independent call per phase, question and NPC.

    NPCs do not see the other questions nor their own answers: an answer cannot depend
    on the order of the questions, and the two phases can be compared.
    """
    answers = []
    for phase, state in states.items():
        for question in questions:
            asked = [n for n in state.npcs.values() if n.id != question.about]
            answers += await _ask(config, phase, state, question, asked, caller)
    return answers


async def _ask(
    config: ResolvedConfig,
    phase: Phase,
    state: WorldState,
    question: Question,
    npcs: list[NpcState],
    caller: LLMCaller,
) -> list[Answer]:
    settings = config.scenario.settings
    about = state.npcs[question.about].name if question.about else ""
    contexts = [
        interview_context(state, settings, npc, question.text, about) for npc in npcs
    ]
    requests = [_request(config, phase, question, context) for context in contexts]
    results = await caller.call(requests)
    return [
        _answer(phase, question, context, request.call_id, result)
        for context, request, result in zip(contexts, requests, results)
    ]


def _request(
    config: ResolvedConfig, phase: Phase, question: Question, context: InterviewContext
) -> LLMRequest:
    settings, npc = config.scenario.settings, context.card.id
    return LLMRequest(
        call_id=f"interview-{phase}-{npc}-{question.id}",
        task="interview",
        npc=npc,
        tick=context.clock.tick,
        prompt_style=settings.prompt_style,
        context=context,
        messages=render("interview", context, settings.prompt_style),
        json_schema=output_schema("interview"),
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        seed=config.scenario.seed,
    )


def _answer(
    phase: Phase,
    question: Question,
    context: InterviewContext,
    call_id: str,
    result: CallResult,
) -> Answer:
    said = result.output
    assert isinstance(said, InterviewOutput)
    shown = {memory.id for memory in context.memories}
    cited = [m for m in dict.fromkeys(said.because_memory_ids) if m in shown]
    unknown = sum(m not in shown for m in said.because_memory_ids)
    return Answer(
        phase=phase,
        npc=context.card.id,
        question_id=question.id,
        question=question.text,
        answer=said.answer,
        emotion=said.emotion,
        because_memory_ids=cited,
        dropped=dict(Counter(unknown_memory=unknown)) if unknown else {},
        valid=result.valid,
        call_id=call_id,
        **of_answer(context, cited).model_dump(),
    )
