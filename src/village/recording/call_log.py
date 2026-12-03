"""calls.jsonl: every LLM call, the future fine-tuning dataset."""

from pathlib import Path

from village.errors import ReplayMismatch
from village.models.records import CallRecord, Message


class CallLog:
    """Writes calls as they finish and keeps them in memory for the summary.

    A resumed run passes the calls it already knows: they are found by `find` instead of
    being made and written again.
    """

    def __init__(self, run_dir: Path, known: list[CallRecord] | None = None) -> None:
        self._file = (run_dir / "calls.jsonl").open("a", encoding="utf-8")
        self._known = {record.call_id: record for record in known or []}
        self.records: list[CallRecord] = []
        self.made = 0  # calls made now, not replayed from the known ones

    def find(self, call_id: str, messages: list[Message]) -> CallRecord | None:
        """The logged answer to this exact call, if any. Each one is used once."""
        record = self._known.pop(call_id, None)
        if record is None:
            return None
        if record.messages != messages:
            raise ReplayMismatch(f"call {call_id} no longer has the same prompt")
        self.records.append(record)
        return record

    def check_all_used_before(self, tick: int) -> None:
        """A new call means that everything logged for earlier ticks was replayed."""
        forgotten = [r.call_id for r in self._known.values() if r.tick < tick]
        if forgotten:
            raise ReplayMismatch(f"logged calls were not made again: {forgotten[:3]}")

    def write(self, record: CallRecord) -> None:
        """Append one call."""
        self.records.append(record)
        self.made += 1
        self._file.write(record.model_dump_json() + "\n")
        self._file.flush()

    def close(self) -> None:
        """Close the file."""
        self._file.close()
