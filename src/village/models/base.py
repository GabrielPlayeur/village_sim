"""Base of the models read from YAML files."""

from pydantic import BaseModel, ConfigDict


class Content(BaseModel):
    """A typo in a key must fail loudly, not be ignored."""

    model_config = ConfigDict(extra="forbid")
