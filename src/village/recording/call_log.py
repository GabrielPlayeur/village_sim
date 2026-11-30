"""calls.jsonl: every LLM call, the future fine-tuning dataset."""

from pathlib import Path

from village.models.records import CallRecord


class CallLog:
    """Writes calls as they finish and keeps them in memory for the summary."""

    def __init__(self, run_dir: Path) -> None:
        self._file = (run_dir / "calls.jsonl").open("w", encoding="utf-8")
        self.records: list[CallRecord] = []

    def write(self, record: CallRecord) -> None:
        """Append one call."""
        self.records.append(record)
        self._file.write(record.model_dump_json() + "\n")
        self._file.flush()

    def close(self) -> None:
        """Close the file."""
        self._file.close()
