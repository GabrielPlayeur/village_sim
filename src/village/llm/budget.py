"""Counts tokens and dollars, and says when to stop."""

from village.errors import BudgetReached
from village.models.options import BudgetLimits
from village.models.records import CallRecord

CHARS_PER_TOKEN = 4  # used when the backend does not report its usage


class Budget:
    """What a run has spent, including before it was resumed."""

    def __init__(self, limits: BudgetLimits | None = None) -> None:
        self.limits = limits or BudgetLimits()
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.estimated_calls = 0
        self.billed_usd = 0.0  # what the backend reported
        self.billed_calls = 0
        self._unbilled_prompt = 0  # tokens of the calls without a reported cost
        self._unbilled_completion = 0

    @property
    def cost_usd(self) -> float | None:
        """Billed cost, plus the price estimate of calls whose cost was not reported.

        None when some calls have no reported cost and there are no prices. The estimate
        ignores cached-token discounts, so it is on the safe side.
        """
        unbilled = self._unbilled_prompt + self._unbilled_completion
        if not unbilled:
            return self.billed_usd if self.billed_calls else None
        if self.limits.price_in is None or self.limits.price_out is None:
            return self.billed_usd if self.billed_calls else None
        return (
            self.billed_usd
            + (
                self._unbilled_prompt * self.limits.price_in
                + self._unbilled_completion * self.limits.price_out
            )
            / 1_000_000
        )

    def add(self, record: CallRecord) -> None:
        """Count one call."""
        prompt, completion = record.prompt_tokens, record.completion_tokens
        if prompt is None or completion is None:
            self.estimated_calls += 1
            attempts = record.retry_count + 1
            asked = sum(len(message.content) for message in record.messages)
            prompt = asked * attempts // CHARS_PER_TOKEN
            answered = sum(map(len, [record.raw_output, *record.failed_outputs]))
            completion = answered // CHARS_PER_TOKEN
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        if record.cost_usd is not None:
            self.billed_usd += record.cost_usd
            self.billed_calls += 1
        else:
            self._unbilled_prompt += prompt
            self._unbilled_completion += completion

    def check(self) -> None:
        """Raise BudgetReached if a limit is reached. Called before spending more."""
        tokens, cost = self.prompt_tokens + self.completion_tokens, self.cost_usd
        limits = self.limits
        if limits.max_tokens is not None and tokens >= limits.max_tokens:
            raise BudgetReached(f"{tokens} tokens used, limit {limits.max_tokens}")
        if limits.max_cost_usd is not None and (cost or 0) >= limits.max_cost_usd:
            raise BudgetReached(f"${cost:.4f} spent, limit ${limits.max_cost_usd}")

    def report(self) -> dict[str, float | int | None]:
        """For the summary."""
        cost = self.cost_usd
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "calls_with_estimated_tokens": self.estimated_calls,
            "calls_with_billed_cost": self.billed_calls,
            "cost_usd": None if cost is None else round(cost, 4),
        }
