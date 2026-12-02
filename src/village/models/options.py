"""How a run calls its models. Saved in run.json, so that a resumed run does the same."""

from typing import Any, Literal

from pydantic import BaseModel, model_validator

Backend = Literal["mock", "openai"]
JsonMode = Literal["schema", "object", "none"]


class ModelChoice(BaseModel):
    """The model that answers one task. Never holds an API key."""

    backend: Backend
    model: str | None
    base_url: str | None


class BudgetLimits(BaseModel):
    """When to stop. Prices are in dollars per million tokens."""

    price_in: float | None = None
    price_out: float | None = None
    max_cost_usd: float | None = None
    max_tokens: int | None = None

    @model_validator(mode="after")
    def _cost_needs_prices(self) -> "BudgetLimits":
        if self.max_cost_usd is not None and None in (self.price_in, self.price_out):
            raise ValueError("--max-cost-usd needs --price-in and --price-out")
        return self


class RunOptions(BaseModel):
    """Everything about the models of a run."""

    tasks: dict[str, ModelChoice]
    json_mode: JsonMode
    extra_body: dict[str, Any] | None
    max_retries: int
    limits: BudgetLimits
    pilot: bool = False  # a trial run, kept out of the training data
