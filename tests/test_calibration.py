"""Check both the released calibration and rejected edits offline."""

import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evaluation/results"


def run_check(*args):
    return subprocess.run(
        [sys.executable, "-B", ROOT / "scripts/check_calibration.py", *args],
        capture_output=True,
        text=True,
        check=False,
    )


class CalibrationTests(unittest.TestCase):
    def test_released_tables(self):
        result = run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        for value in ("0.255", "0.377", "0.342", "0.463"):
            self.assertIn(value, result.stdout)

    def check_edit(self, name, edit, message):
        with tempfile.TemporaryDirectory() as folder:
            for table in ("confusion", "calibration"):
                with (RESULTS / f"{table}.csv").open(newline="") as src:
                    rows = list(csv.reader(src))
                if table == name:
                    edit(rows)
                with (Path(folder) / f"{table}.csv").open("w", newline="") as dst:
                    csv.writer(dst).writerows(rows)
            result = run_check("--results", folder)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)

    def test_checks_every_metric(self):
        with (RESULTS / "calibration.csv").open() as src:
            columns = next(csv.reader(src))
        for i, field in enumerate(columns[1:], start=1):
            with self.subTest(field=field):

                def change(rows):
                    rows[1][i] = "99"

                self.check_edit("calibration", change, field)

    def test_rejects_missing_and_duplicate_rows(self):
        for table in ("confusion", "calibration"):
            with self.subTest(table=table):
                self.check_edit(table, lambda rows: rows.pop(), table)
                self.check_edit(table, lambda rows: rows.append(rows[1]), table)

    def test_rejects_invalid_counts_and_totals(self):
        for count in ("-1", "0.5", "1"):
            with self.subTest(count=count):

                def change(rows):
                    rows[1][2] = count

                self.check_edit("confusion", change, "confusion")

    def test_count_shift_preserves_total_but_changes_agreement(self):
        def change(rows):
            rows[1][2:4] = ["1", "4"]

        self.check_edit("confusion", change, "exact")
