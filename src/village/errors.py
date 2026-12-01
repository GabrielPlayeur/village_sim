"""Reasons to stop a run. All of them leave a run folder that can be resumed."""


class RunStopped(RuntimeError):
    """The run cannot or must not go on for now."""


class BackendDown(RunStopped):
    """The backend keeps failing: stop instead of filling the dataset with fallbacks."""


class BudgetReached(RunStopped):
    """The cost or token limit of the run is reached."""


class ReplayMismatch(RuntimeError):
    """A resumed run does not reproduce its own logs: the code or the files changed."""
