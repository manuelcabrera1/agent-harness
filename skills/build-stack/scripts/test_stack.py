import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "stack.py"
EPIC = 23


def issue(ticket, blocked_by=(), open=True):
    return {"id": ticket, "title": f"Slice {ticket}", "open": open, "blocked_by": list(blocked_by)}


def git_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


class PlanTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.checkout = git_repo(self.home / "checkout")
        self.ledger = self.checkout / ".git" / "stack" / f"{EPIC}.md"

    def plan(self, *issues, command="plan", cwd=None, epic=EPIC):
        epic = {"id": epic, "title": "Epic"}
        files = []
        for name, data in [("epic", epic)] + [(str(i["id"]), i) for i in issues]:
            path = self.home / f"{name}.json"
            path.write_text(json.dumps(data))
            files.append(str(path))
        return subprocess.run(
            [sys.executable, str(SCRIPT), command, "--epic", *files],
            cwd=cwd or self.checkout,
            env={**os.environ, "HOME": str(self.home), "GIT_CEILING_DIRECTORIES": str(self.home)},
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
        lines = self.ledger.read_text().splitlines()
        self.assertIn("| order | ticket | blocked by | state | pane | branch | PR |", lines)
        rows = [line for line in lines if line.startswith("| ") and "pending" in line]
        self.assertEqual(
            rows,
            [
                "| 1 | #1 Slice 1 | - | pending | | | |",
                "| 2 | #2 Slice 2 | #1 | pending | | | |",
                "| 3 | #3 Slice 3 | #1 | pending | | | |",
                "| 4 | #4 Slice 4 | #2, #3 | pending | | | |",
            ],
        )
        self.assertIn(str(self.ledger), result.stdout)

    def test_keeps_the_ledger_in_the_checkout_git_dir_not_in_home(self):
        result = self.plan(issue(1), issue(2, [1]))

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(self.ledger.exists())
        self.assertFalse((self.home / ".claude").exists())

    def test_from_a_linked_worktree_keeps_the_ledger_in_the_main_checkout(self):
        git = ["git", "-C", str(self.checkout), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        worktree = self.home / "worktree"
        subprocess.run([*git, "worktree", "add", "-q", str(worktree)], check=True)

        result = self.plan(issue(1), issue(2, [1]), cwd=worktree)

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(self.ledger.exists())

    def test_outside_a_git_repo_fails_without_writing(self):
        outside = self.home / "outside"
        outside.mkdir()

        result = self.plan(issue(1), issue(2, [1]), cwd=outside)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not in a git repo", result.stderr)
        self.assertEqual(sorted(p.name for p in outside.iterdir()), [])
        self.assertFalse((self.home / ".claude").exists())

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
        result = self.plan(issue(1, [99]), issue(2, open=False), issue(3, [1, 2]))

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

    def test_plans_tickets_of_any_tracker_from_the_tracker_neutral_shape(self):
        result = self.plan(issue("PD-11"), issue("PD-12", ["PD-11", "PD-99"]), issue("PD-13", open=False), epic="PD-10")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        ledger = (self.checkout / ".git" / "stack" / "PD-10.md").read_text()
        self.assertIn("| 1 | #PD-11 Slice PD-11 | - | pending |", ledger)
        self.assertIn("| 2 | #PD-12 Slice PD-12 | #PD-11 | pending |", ledger)
        self.assertNotIn("PD-13", ledger)


LEDGER = """# Ledger epic #40

| order | ticket | blocked by | state | pane | branch | PR |
|---|---|---|---|---|---|---|
| 1 | #41 Store discount codes | - | {state41} | {pane41} | | |
| 2 | #42 Apply a code to the cart total | #41 | pending | | | |
"""

STUB_HERDR = """#!/bin/sh
echo "$@" >> "$HERDR_LOG"
if [ "$1 $2" = "agent get" ]; then
  [ -f "$STUB_AGENTS/$3.json" ] || { echo '{"error":"agent_not_found"}' >&2; exit 1; }
  cat "$STUB_AGENTS/$3.json"
fi
"""


class LedgerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.checkout = git_repo(self.home / "checkout")
        self.stack = self.checkout / ".git" / "stack"
        self.stack.mkdir()
        self.ledger = self.stack / "40.md"
        self.status = self.stack / "40-status"
        self.agents = self.home / "agents"
        self.agents.mkdir()
        self.log = self.home / "herdr.log"
        bin_dir = self.home / "bin"
        bin_dir.mkdir()
        herdr = bin_dir / "herdr"
        herdr.write_text(STUB_HERDR)
        herdr.chmod(0o755)
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "HERDR_LOG": str(self.log),
            "STUB_AGENTS": str(self.agents),
        }

    def write_ledger(self, state41="pending", pane41=""):
        self.ledger.write_text(LEDGER.format(state41=state41, pane41=pane41))

    def run_stack(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=self.checkout, env=self.env, capture_output=True, text=True
        )

    def row(self, ticket):
        return next(line for line in self.ledger.read_text().splitlines() if f"| #{ticket} " in line)

    def agent(self, name, status, seq):
        (self.agents / f"{name}.json").write_text(
            json.dumps({"result": {"agent": {"name": name, "agent_status": status, "state_change_seq": seq}}})
        )

    def write_status(self, ticket, text):
        self.status.mkdir(exist_ok=True)
        (self.status / f"{ticket}.md").write_text(text)

    def herdr_calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def notifications(self):
        return [call for call in self.herdr_calls() if call.startswith("notification show")]


class RecordTest(LedgerTest):
    def test_records_the_pane_and_state_of_one_slice(self):
        self.write_ledger()

        result = self.run_stack("record", "40", "41", "--pane", "slice-41", "--state", "running")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.row(41), "| 1 | #41 Store discount codes | - | running | slice-41 | | |")
        self.assertEqual(self.row(42), "| 2 | #42 Apply a code to the cart total | #41 | pending | | | |")

    def test_keeps_the_columns_it_is_not_given(self):
        self.write_ledger(state41="running", pane41="slice-41")

        result = self.run_stack("record", "40", "41", "--branch", "41-store-codes", "--pr", "https://pr/7")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.row(41), "| 1 | #41 Store discount codes | - | running | slice-41 | 41-store-codes | https://pr/7 |"
        )

    def test_refuses_a_ticket_outside_the_ledger(self):
        self.write_ledger()
        before = self.ledger.read_text()

        result = self.run_stack("record", "40", "99", "--state", "running")

        self.assertEqual(result.returncode, 1)
        self.assertIn("#99", result.stderr)
        self.assertEqual(self.ledger.read_text(), before)

    def test_refuses_an_epic_without_a_ledger(self):
        result = self.run_stack("record", "77", "41", "--state", "running")

        self.assertEqual(result.returncode, 1)
        self.assertIn("77.md", result.stderr)


class WatchTest(LedgerTest):
    def setUp(self):
        super().setUp()
        self.write_ledger(state41="running", pane41="slice-41")

    def watch(self):
        return self.run_stack("watch", "40", "--once")

    def test_notifies_by_ticket_when_an_agent_settles_without_a_milestone(self):
        self.agent("slice-41", "idle", 5)

        result = self.watch()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("#41 Store discount codes waits for you", result.stdout)
        [notification] = self.notifications()
        self.assertIn("#41 Store discount codes waits for you", notification)
        self.assertIn("--sound request", notification)
        self.assertNotIn("wP:", notification)

    def test_notifies_once_per_settled_state(self):
        self.agent("slice-41", "idle", 5)
        self.watch()

        result = self.watch()

        self.assertEqual(result.stdout, "")
        self.assertEqual(len(self.notifications()), 1)

    def test_notifies_again_when_the_agent_settles_after_working(self):
        self.agent("slice-41", "idle", 5)
        self.watch()
        self.agent("slice-41", "working", 6)
        self.watch()
        self.agent("slice-41", "done", 7)

        self.watch()

        self.assertEqual(len(self.notifications()), 2)

    def test_a_working_agent_is_left_alone(self):
        self.agent("slice-41", "working", 5)

        result = self.watch()

        self.assertEqual(result.stdout, "")
        self.assertEqual(self.notifications(), [])

    def test_records_a_milestone_from_the_status_file_without_notifying(self):
        self.agent("slice-41", "idle", 5)
        self.write_status(41, "branch: 41-store-codes\npr: https://pr/7\nstate: pr-open\n")

        result = self.watch()

        self.assertEqual(
            self.row(41),
            "| 1 | #41 Store discount codes | - | pr-open | slice-41 | 41-store-codes | https://pr/7 |",
        )
        self.assertIn("#41 Store discount codes: pr-open https://pr/7", result.stdout)
        self.assertEqual(self.notifications(), [])

    def test_a_blocked_slice_is_recorded_and_notified_with_its_reason(self):
        self.agent("slice-41", "idle", 5)
        self.write_status(41, "branch: 41-store-codes\nblocked: the push is rejected\n")

        result = self.watch()

        self.assertIn("| blocked |", self.row(41))
        [notification] = self.notifications()
        self.assertIn("#41 Store discount codes is blocked", notification)
        self.assertIn("the push is rejected", notification)
        self.assertIn("blocked", result.stdout)

    def test_a_slice_that_goes_on_after_a_block_leaves_the_blocked_state(self):
        self.agent("slice-41", "working", 5)
        self.write_status(41, "branch: 41-store-codes\nblocked: the push is rejected\n")
        self.watch()
        self.write_status(41, "branch: 41-store-codes\npr: https://pr/7\nstate: pr-open\n")

        self.watch()

        self.assertIn("| pr-open |", self.row(41))

    def test_an_open_pr_notifies_only_when_herdr_sees_a_question(self):
        self.write_ledger(state41="pr-open", pane41="slice-41")
        self.agent("slice-41", "idle", 5)
        self.watch()
        self.agent("slice-41", "blocked", 6)

        result = self.watch()

        self.assertEqual(result.stdout, "#41 Store discount codes waits for you\n")
        self.assertEqual(len(self.notifications()), 1)

    def test_a_blocked_state_without_a_reason_is_still_notified(self):
        self.agent("slice-41", "working", 5)
        self.write_status(41, "state: blocked\n")

        self.watch()

        self.assertIn("| blocked |", self.row(41))
        self.assertEqual(len(self.notifications()), 1)

    def test_exits_when_no_slice_is_left_to_watch(self):
        self.write_ledger(state41="ci-green", pane41="slice-41")

        result = subprocess.run(
            [sys.executable, str(SCRIPT), "watch", "40"], cwd=self.checkout, env=self.env, capture_output=True, text=True, timeout=10
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("nothing to watch", result.stdout)

    def test_an_agent_that_is_gone_is_notified(self):
        result = self.watch()

        self.assertIn("#41 Store discount codes has no agent", result.stdout)
        self.assertEqual(len(self.notifications()), 1)

    def test_skips_slices_without_a_pane_and_green_slices(self):
        self.write_ledger(state41="ci-green", pane41="slice-41")
        self.agent("slice-41", "idle", 5)

        result = self.watch()

        self.assertIn("nothing to watch", result.stdout)
        self.assertEqual(self.herdr_calls(), [])


THREE_SLICES = """# Ledger epic #40

| order | ticket | blocked by | state | pane | branch | PR |
|---|---|---|---|---|---|---|
{rows}
"""
TITLES = {41: "Store discount codes", 42: "Apply a code to the cart total", 43: "Integration and evidence"}


class ThreeSlicesTest(LedgerTest):
    def write_slices(self, **slices):
        rows = []
        for position, ticket in enumerate(TITLES, start=1):
            state, branch = slices.get(f"s{ticket}", ("pending", ""))
            pane = "" if state == "pending" else f"slice-{ticket}"
            rows.append(f"| {position} | #{ticket} {TITLES[ticket]} | - | {state} | {pane} | {branch} | |")
        self.ledger.write_text(THREE_SLICES.format(rows="\n".join(rows)))


class NextTest(ThreeSlicesTest):
    def next(self):
        return self.run_stack("next", "40", "--default-branch", "main")

    def test_waits_while_the_slice_below_has_no_pr(self):
        self.write_slices(s41=("running", ""))

        result = self.next()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "wait: #41 Store discount codes has no PR yet\n")

    def test_waits_while_the_slice_below_is_blocked_before_its_pr(self):
        self.write_slices(s41=("blocked", "41-store-codes"))

        result = self.next()

        self.assertTrue(result.stdout.startswith("wait: #41 Store discount codes"), result.stdout)

    def test_starts_the_next_slice_stacked_on_the_branch_below(self):
        self.write_slices(s41=("pr-open", "41-store-codes"))

        result = self.next()

        self.assertEqual(
            result.stdout,
            "start: #42 Apply a code to the cart total\nposition: 2/3\nbase: 41-store-codes\nnext: #43\n",
        )

    def test_the_bottom_slice_targets_the_default_branch(self):
        self.write_slices()

        result = self.next()

        self.assertEqual(
            result.stdout, "start: #41 Store discount codes\nposition: 1/3\nbase: main\nnext: #42\n"
        )

    def test_resumes_after_the_slices_already_pushed(self):
        self.write_slices(s41=("ci-green", "41-store-codes"), s42=("pr-open", "42-apply-code"))

        result = self.next()

        self.assertEqual(
            result.stdout, "start: #43 Integration and evidence\nposition: 3/3\nbase: 42-apply-code\nnext: none\n"
        )


class TurnTest(ThreeSlicesTest):
    def setUp(self):
        super().setUp()
        self.write_slices(s41=("pr-open", "41-store-codes"), s42=("pr-open", "42-apply-code"), s43=("running", ""))

    def turn(self, ticket, action):
        return self.run_stack("turn", "40", str(ticket), action)

    def test_a_turn_held_above_is_refused_and_queues_the_asker(self):
        self.turn(43, "take")

        result = self.turn(41, "take")

        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "wait: #43 Integration and evidence holds the write turn\n")
        self.assertEqual(json.loads((self.stack / "40-turn.json").read_text()), {"queue": ["43", "41"]})

    def test_an_open_pr_above_hands_the_turn_to_the_next_in_queue(self):
        self.turn(43, "take")
        self.turn(41, "take")
        self.agent("slice-43", "working", 5)
        self.write_status(43, "branch: 43-evidence\npr: https://pr/9\nstate: pr-open\n")

        self.run_stack("watch", "40", "--once")

        result = self.turn(41, "take")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout, "turn: #41 Store discount codes\n")

    def test_a_slice_seen_first_at_ci_green_still_hands_the_turn_on(self):
        self.turn(43, "take")
        self.turn(41, "take")
        self.agent("slice-43", "working", 5)
        self.write_status(43, "branch: 43-evidence\npr: https://pr/9\nstate: ci-green\n")

        self.run_stack("watch", "40", "--once")

        self.assertEqual(self.turn(41, "take").returncode, 0)

    def test_a_released_turn_is_free(self):
        self.turn(41, "take")

        self.turn(41, "release")

        result = self.turn(43, "take")
        self.assertEqual(result.stdout, "turn: #43 Integration and evidence\n")


class WholeStackTest(ThreeSlicesTest):
    def test_three_slices_go_from_plan_to_one_green_stack(self):
        self.write_slices()
        base = "main"
        for position, ticket in enumerate(TITLES, start=1):
            start = self.run_stack("next", "40", "--default-branch", "main").stdout
            self.assertIn(f"start: #{ticket} ", start)
            self.assertIn(f"position: {position}/3\nbase: {base}\n", start)
            self.assertEqual(self.run_stack("turn", "40", str(ticket), "take").returncode, 0)
            self.run_stack("record", "40", str(ticket), "--pane", f"slice-{ticket}", "--state", "running")
            self.agent(f"slice-{ticket}", "working", position)
            base = f"{ticket}-branch"
            self.write_status(ticket, f"branch: {base}\npr: https://pr/{ticket}\nstate: pr-open\n")
            self.run_stack("watch", "40", "--once")

        self.assertEqual(self.run_stack("next", "40", "--default-branch", "main").stdout.split(":")[0], "none")
        for ticket in TITLES:
            self.write_status(ticket, f"branch: {ticket}-branch\npr: https://pr/{ticket}\nstate: ci-green\n")
        self.run_stack("watch", "40", "--once")
        self.run_stack("watch", "40")
        self.run_stack("watch", "40")

        self.assertEqual(len([n for n in self.notifications() if "open and green" in n]), 1)
        for ticket in TITLES:
            self.assertNotIn("| |", self.row(ticket))


class StackDoneTest(ThreeSlicesTest):
    def test_a_stack_all_green_is_notified_once(self):
        self.write_slices(**{f"s{t}": ("ci-green", f"{t}-branch") for t in TITLES})

        first = self.run_stack("watch", "40")
        self.run_stack("watch", "40")

        self.assertIn("nothing to watch", first.stdout)
        [notification] = self.notifications()
        self.assertIn("#40 stack is open and green", notification)

    def test_a_restacked_slice_back_at_pr_open_holds_the_notification(self):
        self.write_slices(**{f"s{t}": ("ci-green", f"{t}-branch") for t in TITLES})
        self.agent("slice-42", "working", 5)
        self.write_status(42, "branch: 42-branch\npr: https://pr/8\nstate: pr-open\n")

        self.run_stack("watch", "40", "--once")

        self.assertIn("| pr-open |", self.row(42))
        self.assertEqual(self.notifications(), [])


class DriftTest(ThreeSlicesTest):
    def setUp(self):
        super().setUp()
        self.write_slices(s41=("running", ""))
        self.agent("slice-41", "working", 5)

    def watch(self):
        return self.run_stack("watch", "40", "--once")

    def next(self):
        return self.run_stack("next", "40", "--default-branch", "main")

    def test_a_drift_holds_the_slice_it_names_and_records_why(self):
        self.write_status(41, "drift: #43 the evidence covers refunds too\n")

        result = self.watch()

        self.assertIn("| held |", self.row(43))
        self.assertIn("| pending |", self.row(42))
        self.assertIn("## Drift\n\n- #41 on #43: the evidence covers refunds too\n", self.ledger.read_text())
        self.assertIn("#43 Integration and evidence is held: drift from #41", result.stdout)
        [notification] = self.notifications()
        self.assertIn("#43 Integration and evidence is held", notification)
        self.assertIn("the evidence covers refunds too", notification)

    def test_a_drift_already_recorded_is_neither_recorded_nor_notified_again(self):
        self.write_status(41, "drift: #43 the evidence covers refunds too\n")
        self.watch()

        result = self.watch()

        self.assertEqual(result.stdout, "")
        self.assertEqual(self.ledger.read_text().count("- #41 on #43"), 1)
        self.assertEqual(len(self.notifications()), 1)

    def test_a_drift_on_a_started_slice_is_reported_without_holding_it(self):
        self.write_slices(s41=("pr-open", "41-store-codes"), s42=("running", ""))
        self.agent("slice-42", "working", 5)
        self.write_status(42, "drift: #41 codes are stored lowercase\n")

        result = self.watch()

        self.assertIn("| pr-open |", self.row(41))
        self.assertIn("#41 Store discount codes has already started: drift from #42", result.stdout)
        self.assertIn("codes are stored lowercase", result.stdout)

    def test_next_waits_on_a_held_slice(self):
        self.write_slices(s41=("pr-open", "41-store-codes"), s42=("pr-open", "42-apply-code"), s43=("held", ""))

        result = self.next()

        self.assertEqual(result.stdout, "wait: #43 Integration and evidence is held for a ticket edit\n")

    def test_a_resumed_slice_is_not_held_again_and_starts(self):
        self.write_status(41, "drift: #43 the evidence covers refunds too\n")
        self.watch()
        self.run_stack("record", "40", "43", "--state", "pending")
        self.run_stack("record", "40", "41", "--state", "pr-open", "--branch", "41-store-codes")
        self.run_stack("record", "40", "42", "--state", "pr-open", "--branch", "42-apply-code")

        self.watch()

        self.assertIn("| pending |", self.row(43))
        self.assertTrue(self.next().stdout.startswith("start: #43 Integration and evidence"))

    def test_a_slice_the_drift_does_not_name_still_starts(self):
        self.write_status(41, "drift: #43 the evidence covers refunds too\n")
        self.watch()
        self.write_status(41, "branch: 41-store-codes\npr: https://pr/7\nstate: pr-open\ndrift: #43 the evidence covers refunds too\n")
        self.watch()

        result = self.next()

        self.assertTrue(result.stdout.startswith("start: #42 Apply a code to the cart total"), result.stdout)

    def test_a_milestone_and_a_drift_in_one_pass_are_both_recorded(self):
        self.run_stack("turn", "40", "41", "take")
        self.write_status(41, "branch: 41-store-codes\npr: https://pr/7\nstate: pr-open\ndrift: #43 the evidence covers refunds too\n")

        result = self.watch()

        self.assertIn("| pr-open |", self.row(41))
        self.assertIn("| held |", self.row(43))
        self.assertIn("#41 Store discount codes: pr-open https://pr/7", result.stdout)
        self.assertEqual(json.loads((self.stack / "40-turn.json").read_text())["queue"], [])

    def test_a_second_drift_on_a_held_slice_is_notified_as_held(self):
        self.write_slices(s41=("pr-open", "41-store-codes"), s42=("running", ""), s43=("held", ""))
        self.agent("slice-42", "working", 5)
        self.write_status(42, "drift: #43 the evidence shows the code in the receipt\n")

        result = self.watch()

        self.assertIn("#43 Integration and evidence is held: drift from #42", result.stdout)
        self.assertTrue(any("#43 Integration and evidence is held" in n for n in self.notifications()))


class ConcurrentRecordTest(ThreeSlicesTest):
    def test_a_record_between_load_and_save_survives(self):
        self.write_slices(s41=("running", ""), s43=("held", ""))
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import stack

        with contextlib.chdir(self.checkout):
            ledger = stack.Ledger(40)
            self.run_stack("record", "40", "43", "--state", "pending")
            ledger.record(41, state="pr-open")
            ledger.add_drift("- #41 on #42: codes are stored lowercase")

        self.assertIn("| pr-open |", self.row(41))
        self.assertIn("| pending |", self.row(43))
        self.assertIn("- #41 on #42: codes are stored lowercase", self.ledger.read_text())


STUB_GH = """#!/bin/sh
pr="$STUB_PRS/${3##*/}"
cat "$pr"
[ -f "$pr.after" ] && mv "$pr.after" "$pr"
exit 0
"""


class CleanTest(ThreeSlicesTest):
    def setUp(self):
        super().setUp()
        self.prs = self.home / "prs"
        self.prs.mkdir()
        gh = self.home / "bin" / "gh"
        gh.write_text(STUB_GH)
        gh.chmod(0o755)
        self.env["STUB_PRS"] = str(self.prs)

    def write_stack(self, **states):
        rows = []
        for position, (ticket, pr) in enumerate([(41, 7), (42, 8), (43, 9)], start=1):
            state = states.get(f"pr{pr}", "MERGED")
            url = "" if state is None else f"https://github.com/acme/shop/pull/{pr}"
            rows.append(f"| {position} | #{ticket} {TITLES[ticket]} | - | ci-green | slice-{ticket} | {ticket}-branch | {url} |")
            if state:
                (self.prs / str(pr)).write_text(json.dumps({"state": state}))
        self.ledger.write_text(THREE_SLICES.format(rows="\n".join(rows)))
        (self.stack / "40-notes.md").write_text("notes")
        self.write_status(41, "state: ci-green\n")
        (self.stack / "40-turn.json").write_text('{"queue": []}')
        (self.stack / "40-turn.lock").write_text("")
        (self.stack / "40.lock").write_text("")
        (self.stack / "40-watch.json").write_text("{}")
        (self.stack / "41.md").write_text("another epic's ledger")

    def test_deletes_the_epic_state_once_every_pr_is_merged(self):
        self.write_stack()

        result = self.run_stack("clean", "40")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(p.name for p in self.stack.iterdir()), ["41.md"])

    def test_an_open_pr_or_a_slice_without_one_keeps_every_file(self):
        self.write_stack(pr8="OPEN", pr9=None)
        before = sorted(p.name for p in self.stack.iterdir())

        result = self.run_stack("clean", "40")

        self.assertEqual(result.returncode, 1)
        self.assertIn("#42 Apply a code to the cart total: https://github.com/acme/shop/pull/8 is open", result.stdout)
        self.assertIn("#43 Integration and evidence: no PR", result.stdout)
        self.assertNotIn("#41", result.stdout)
        self.assertEqual(sorted(p.name for p in self.stack.iterdir()), before)

    def test_a_pr_closed_without_merging_stops_the_wait(self):
        self.write_stack(pr8="CLOSED", pr9="OPEN")

        result = subprocess.run(
            [sys.executable, str(SCRIPT), "clean", "40", "--wait"],
            cwd=self.checkout, env=self.env, capture_output=True, text=True, timeout=10,
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("pull/8 is closed", result.stdout)
        self.assertTrue(self.ledger.exists())

    def test_the_wait_deletes_the_state_once_the_last_pr_merges(self):
        self.write_stack(pr9="OPEN")
        (self.prs / "9.after").write_text(json.dumps({"state": "MERGED"}))
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import stack

        with contextlib.chdir(self.checkout), mock.patch.dict(os.environ, self.env), mock.patch.object(
            stack, "MERGE_POLL_SECONDS", 0
        ), contextlib.redirect_stdout(io.StringIO()) as out:
            stack.clean(40, wait=True)

        self.assertIn("its state is deleted", out.getvalue())
        self.assertEqual(sorted(p.name for p in self.stack.iterdir()), ["41.md"])

    def test_a_slice_without_a_pr_stops_the_wait(self):
        self.write_stack(pr9=None)

        result = subprocess.run(
            [sys.executable, str(SCRIPT), "clean", "40", "--wait"],
            cwd=self.checkout, env=self.env, capture_output=True, text=True, timeout=10,
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("#43 Integration and evidence: no PR", result.stdout)
        self.assertTrue(self.ledger.exists())


if __name__ == "__main__":
    unittest.main()
