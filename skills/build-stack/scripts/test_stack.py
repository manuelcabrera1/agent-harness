import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "stack.py"
EPIC = 23


def issue(number, blocked_by=(), state="OPEN"):
    return {
        "number": number,
        "title": f"Slice {number}",
        "state": state,
        "body": "## Acceptance criteria\n\n- [ ] it works\n",
        "blockedBy": {"nodes": [{"number": n} for n in blocked_by]},
    }


class PlanTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.ledger = self.home / ".claude" / "stack" / f"{EPIC}.md"

    def plan(self, *issues, command="plan"):
        epic = {"number": EPIC, "subIssues": {"nodes": [{"number": i["number"]} for i in issues]}}
        files = []
        for name, data in [("epic", epic)] + [(str(i["number"]), i) for i in issues]:
            path = self.home / f"{name}.json"
            path.write_text(json.dumps(data))
            files.append(str(path))
        return subprocess.run(
            [sys.executable, str(SCRIPT), command, "--epic", *files],
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True,
            text=True,
        )

    def test_stops_without_an_evidence_ticket(self):
        result = self.plan(issue(1), issue(2, [1]), issue(3, [1]))

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no evidence ticket", result.stdout)
        self.assertFalse(self.ledger.exists())

    def test_a_top_ticket_blocked_only_transitively_is_the_evidence_ticket(self):
        result = self.plan(issue(1), issue(2, [1]), issue(3, [2]))

        self.assertEqual(result.returncode, 0, result.stdout)

    def test_writes_a_pending_row_per_slice_in_order(self):
        result = self.plan(issue(4, [2, 3]), issue(3, [1]), issue(2, [1]), issue(1))

        self.assertEqual(result.returncode, 0, result.stdout)
        rows = [line for line in self.ledger.read_text().splitlines() if line.startswith("| ") and "pending" in line]
        self.assertEqual(
            rows,
            [
                "| 1 | #1 Slice 1 | - | pending | | | | |",
                "| 2 | #2 Slice 2 | #1 | pending | | | | |",
                "| 3 | #3 Slice 3 | #1 | pending | | | | |",
                "| 4 | #4 Slice 4 | #2, #3 | pending | | | | |",
            ],
        )
        self.assertIn(str(self.ledger), result.stdout)

    def test_check_shows_the_order_without_writing_the_ledger(self):
        result = self.plan(issue(2, [1]), issue(1), command="check")

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("1. #1 Slice 1\n2. #2 Slice 2", result.stdout)
        self.assertFalse(self.ledger.exists())

    def test_leaves_an_existing_ledger_untouched(self):
        self.ledger.parent.mkdir(parents=True)
        self.ledger.write_text("orchestrator's state")

        result = self.plan(issue(1), issue(2, [1]))

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.ledger.read_text(), "orchestrator's state")
        self.assertIn("already exists", result.stdout)

    def test_ignores_closed_sub_issues_and_blockers_outside_the_epic(self):
        result = self.plan(issue(1, [99]), issue(2, state="CLOSED"), issue(3, [1, 2]))

        self.assertEqual(result.returncode, 0, result.stdout)
        ledger = self.ledger.read_text()
        self.assertIn("| 1 | #1 Slice 1 | - | pending |", ledger)
        self.assertIn("| 2 | #3 Slice 3 | #1 | pending |", ledger)
        self.assertNotIn("#2 Slice 2", ledger)

    def test_a_cycle_stops_the_run_naming_only_its_tickets_with_the_other_problems(self):
        result = self.plan(issue(1, [3]), issue(2, [1]), issue(3, [2]), issue(4, [3]), issue(5))

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cycle: #1, #2, #3", result.stdout)
        self.assertIn("no evidence ticket", result.stdout)
        self.assertFalse(self.ledger.exists())

    def test_a_cycle_alone_is_not_reported_as_a_missing_evidence_ticket(self):
        result = self.plan(issue(1, [2]), issue(2, [1]))

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "- cycle: #1, #2\n")


if __name__ == "__main__":
    unittest.main()
