#!/usr/bin/env python3
"""Order an epic's slices, check the stack's structure and write its ledger.

  stack.py check --epic <epic.json> <sub-issue.json>...   print the slices in order
  stack.py plan  --epic <epic.json> <sub-issue.json>...   the same, and write STACK/<epic>.md
  stack.py record <epic> <ticket> [--pane] [--branch] [--pr] [--state]   update one slice's row
  stack.py next <epic> --default-branch <b>   the slice to start, its position, base and next ticket
  stack.py turn <epic> <ticket> take [--wait] | release   queue for or give back the write turn
  stack.py watch <epic> [--once]   watch every started slice until something happens
  stack.py clean <epic> [--wait]   delete the epic's state once every PR is merged

STACK is <git common dir>/stack of the checkout it runs from: one per repo, shared by its linked
worktrees and never committed. Run every command from the epic's checkout.

Each file is the JSON the tracker's **read** operation prints. check and plan exit 1, listing every
problem, when the structure fails. An existing ledger is never overwritten.

watch reads each started slice's agent (`herdr agent get slice-<n>`) and its status file,
STACK/<epic>-status/<n>.md (`branch:`, `pr:`, `state:` or `blocked:` lines). It records
every milestone in the ledger, raises a herdr notification named after the slice's ticket when an
agent settles with nothing to report or a slice is blocked, prints each event and exits. Once a
slice's PR is open its agent settles on every CI event, so only herdr's question UI counts then.
A slice reaching pr-open releases its write turn; a ledger all ci-green is notified once.
A `drift: #<n> <what>` line names a ticket whose scope the slice changed: watch records it once
under the ledger's `## Drift`, holds slice #<n> when it is still pending, and notifies.

next starts a slice only once every slice before it in the ledger has a pushed PR (pr-open or
ci-green), and waits at a held slice until `record --state pending` resumes it. A re-run resumes
without redoing finished slices. The write turn is a FIFO queue in
STACK/<epic>-turn.json: its first ticket is the only agent writing to the checkout.

clean deletes every STACK/<epic>.* and STACK/<epic>-* file once each ledger PR is merged, and
otherwise exits 1 naming the rest; --wait polls until then, and stops at a slice without a PR
or a PR closed unmerged.
"""

import argparse
import contextlib
import fcntl
import heapq
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text())


def blockers(issue):
    return {node["number"] for node in issue.get("blockedBy", {}).get("nodes", [])}


def has_evidence_ticket(slices):
    numbers = set(slices)
    return any(reachable(n, slices) - {n} == numbers - {n} for n in numbers)


def reachable(number, slices):
    seen, pending = set(), [number]
    while pending:
        for blocker in slices[pending.pop()]["blockers"]:
            if blocker not in seen:
                seen.add(blocker)
                pending.append(blocker)
    return seen


def cycles(slices):
    found = []
    for number in sorted(slices):
        if number in reachable(number, slices) and not any(number in c for c in found):
            found.append(sorted(n for n in reachable(number, slices) if number in reachable(n, slices)))
    return found


def topological_order(slices):
    pending = {n: set(s["blockers"]) for n, s in slices.items()}
    ready = [n for n, b in pending.items() if not b]
    heapq.heapify(ready)
    order = []
    while ready:
        number = heapq.heappop(ready)
        order.append(number)
        for other, remaining in pending.items():
            if number in remaining:
                remaining.discard(number)
                if not remaining:
                    heapq.heappush(ready, other)
    return order


LEDGER_HEADER = """# Ledger epic #{epic}

| order | ticket | blocked by | state | pane | branch | PR |
|---|---|---|---|---|---|---|
"""


def render_ledger(epic, order, slices):
    rows = []
    for position, number in enumerate(order, start=1):
        issue = slices[number]["issue"]
        blocked = ", ".join(f"#{b}" for b in sorted(slices[number]["blockers"])) or "-"
        rows.append(f"| {position} | #{number} {issue['title']} | {blocked} | pending | | | |")
    return LEDGER_HEADER.format(epic=epic) + "\n".join(rows) + "\n"


def check_structure(issues):
    open_issues = [i for i in issues if i["state"] == "OPEN"]
    numbers = {i["number"] for i in open_issues}
    slices = {i["number"]: {"issue": i, "blockers": blockers(i) & numbers} for i in open_issues}
    problems = [f"cycle: {', '.join(f'#{n}' for n in c)}" for c in cycles(slices)]
    if not has_evidence_ticket(slices):
        problems.append("no evidence ticket: no sub-issue is blocked by every other one")
    return problems, topological_order(slices), slices


COLUMNS = ["order", "ticket", "blocked by", "state", "pane", "branch", "PR"]
SETTLED = {"idle", "done", "blocked"}
PUSHED = {"pr-open", "ci-green"}
POLL_SECONDS = 15
MERGE_POLL_SECONDS = 300
DRIFT_HEADER = "## Drift"


def ticket_number(cell):
    return cell.split(" ", 1)[0].lstrip("#")


def stack_dir():
    result = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True
    )
    if result.returncode != 0:
        raise SystemExit("stack.py: run it from the epic's checkout: this directory is not in a git repo")
    return Path(result.stdout.strip()) / "stack"


class Ledger:
    def __init__(self, epic):
        self.path = stack_dir() / f"{epic}.md"
        if not self.path.exists():
            raise SystemExit(f"stack.py: no ledger at {self.path}")
        self.lines = self.path.read_text().splitlines()

    def _index(self, ticket):
        for i, line in enumerate(self.lines):
            cells = self._cells(line)
            if cells and ticket_number(cells[1]) == str(ticket):
                return i
        return None

    @staticmethod
    def _cells(line):
        if not line.startswith("| ") or line.startswith("|---"):
            return None
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        return cells if len(cells) == len(COLUMNS) and cells[0] != "order" else None

    def slices(self):
        return [dict(zip(COLUMNS, c)) for c in map(self._cells, self.lines) if c]

    @contextlib.contextmanager
    def _rewrite(self):
        """watch, the orchestrator and babysit agents write the ledger at once: each write rereads
        it under an exclusive lock, so it never saves over a row another process changed."""
        with open(self.path.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.lines = self.path.read_text().splitlines()
            yield
            self.path.write_text("\n".join(self.lines) + "\n")

    def record(self, ticket, **values):
        with self._rewrite():
            index = self._index(ticket)
            if index is None:
                raise SystemExit(f"stack.py: #{ticket} is not in {self.path}")
            row = dict(zip(COLUMNS, self._cells(self.lines[index])))
            row.update({k: v for k, v in values.items() if v is not None})
            self.lines[index] = "|" + "|".join(f" {row[c]} " if row[c] else " " for c in COLUMNS) + "|"

    def has_drift(self, line):
        return line in self.lines

    def add_drift(self, line):
        with self._rewrite():
            if DRIFT_HEADER not in self.lines:
                self.lines += ["", DRIFT_HEADER, ""]
            self.lines.append(line)


def read_drifts(epic, ticket):
    path = stack_dir() / f"{epic}-status" / f"{ticket}.md"
    if not path.exists():
        return []
    drifts = []
    for line in path.read_text().splitlines():
        key, _, value = line.partition(":")
        target, _, what = value.strip().partition(" ")
        if key.strip() == "drift" and target.startswith("#"):
            drifts.append((target.lstrip("#"), what.strip()))
    return drifts


def record_drifts(epic, ledger, ticket):
    events = []
    rows = {ticket_number(row["ticket"]): row for row in ledger.slices()}
    for target, what in read_drifts(epic, ticket):
        line = f"- #{ticket} on #{target}: {what}"
        if target not in rows or ledger.has_drift(line):
            continue
        ledger.add_drift(line)
        label = rows[target]["ticket"]
        if rows[target]["state"] in {"pending", "held"}:
            ledger.record(target, state="held")
            events.append(f"{label} is held: drift from #{ticket}: {what}")
            notify(f"{label} is held", f"Drift from #{ticket}: {what}")
        else:
            events.append(f"{label} has already started: drift from #{ticket}: {what}")
    return events


def read_status(epic, ticket):
    path = stack_dir() / f"{epic}-status" / f"{ticket}.md"
    if not path.exists():
        return {}
    status = {}
    for line in path.read_text().splitlines():
        key, sep, value = line.partition(":")
        if sep:
            status[key.strip()] = value.strip()
    if "blocked" in status:
        status["state"] = "blocked"
    return status


def herdr_agent(name):
    result = subprocess.run(["herdr", "agent", "get", name], capture_output=True, text=True)
    if result.returncode != 0:
        return None
    return json.loads(result.stdout)["result"]["agent"]


def notify(title, body):
    subprocess.run(["herdr", "notification", "show", title, "--body", body, "--sound", "request"], capture_output=True)


def watch_once(epic):
    """Return the events of one pass over the started slices, or None when none is left to watch."""
    ledger = Ledger(epic)
    seen_path = stack_dir() / f"{epic}-watch.json"
    seen = json.loads(seen_path.read_text()) if seen_path.exists() else {}
    for row in ledger.slices():
        ticket = ticket_number(row["ticket"])
        if row["state"] == "ci-green" and read_status(epic, ticket).get("state") == "pr-open":
            ledger.record(ticket, state="pr-open")
            seen.pop("done", None)
    watched = [row for row in ledger.slices() if row["pane"] and row["state"] != "ci-green"]
    if not watched:
        if all(row["state"] == "ci-green" for row in ledger.slices()) and not seen.get("done"):
            seen["done"] = True
            seen_path.write_text(json.dumps(seen))
            notify(f"#{epic} stack is open and green", "Every PR is open with CI green. Nothing was merged.")
        return None
    events = []
    for row in watched:
        ticket = ticket_number(row["ticket"])
        label = row["ticket"]
        status = read_status(epic, ticket)
        state = status.get("state")
        milestone = state and (state, status.get("branch", ""), status.get("pr", "")) != (
            row["state"],
            row["branch"],
            row["PR"],
        )
        if milestone:
            if state in PUSHED and not row["PR"]:
                Turn(epic).release(ticket)
            ledger.record(ticket, state=state, branch=status.get("branch"), PR=status.get("pr"))
            if state == "blocked":
                reason = status.get("blocked", "")
                events.append(f"{label} is blocked: {reason}".rstrip(": "))
                notify(f"{label} is blocked", reason)
            else:
                events.append(f"{label}: {state} {status.get('pr', '')}".rstrip())
        events += record_drifts(epic, ledger, ticket)

        agent = herdr_agent(row["pane"])
        if agent is None:
            if seen.get(ticket) != "gone":
                seen[ticket] = "gone"
                events.append(f"{label} has no agent")
                notify(f"{label} has no agent", "Its pane no longer runs the slice's agent.")
            continue
        asking = SETTLED if (state or row["state"]) != "pr-open" else {"blocked"}
        settled = agent["agent_status"] in asking and seen.get(ticket) != agent["state_change_seq"]
        if settled:
            seen[ticket] = agent["state_change_seq"]
            if not milestone:
                events.append(f"{label} waits for you")
                notify(f"{label} waits for you", "Its agent is waiting for an answer in its pane.")
    seen_path.write_text(json.dumps(seen))
    return events


def next_slice(epic, default_branch):
    rows = Ledger(epic).slices()
    for position, row in enumerate(rows, start=1):
        if row["state"] == "pending":
            base = rows[position - 2]["branch"] if position > 1 else default_branch
            above = f"#{ticket_number(rows[position]['ticket'])}" if position < len(rows) else "none"
            return f"start: {row['ticket']}\nposition: {position}/{len(rows)}\nbase: {base}\nnext: {above}"
        if row["state"] == "held":
            return f"wait: {row['ticket']} is held for a ticket edit"
        if row["state"] not in PUSHED:
            return f"wait: {row['ticket']} has no PR yet"
    return "none: every slice has started"


class Turn:
    """The FIFO queue of the write turn. Watch, the orchestrator and babysit agents update it at
    once, so every read-modify-write runs under an exclusive lock."""

    def __init__(self, epic):
        self.path = stack_dir() / f"{epic}-turn.json"
        self.lock = stack_dir() / f"{epic}-turn.lock"

    @contextlib.contextmanager
    def _queue(self):
        with open(self.lock, "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            queue = json.loads(self.path.read_text())["queue"] if self.path.exists() else []
            yield queue
            self.path.write_text(json.dumps({"queue": queue}))

    def take(self, ticket):
        with self._queue() as queue:
            if ticket not in queue:
                queue.append(ticket)
            return queue[0]

    def release(self, ticket):
        with self._queue() as queue:
            if ticket in queue:
                queue.remove(ticket)


def slice_label(epic, ticket):
    rows = Ledger(epic).slices()
    return next((row["ticket"] for row in rows if ticket_number(row["ticket"]) == ticket), f"#{ticket}")


def take_turn(epic, ticket, wait):
    holder = Turn(epic).take(ticket)
    while wait and holder != ticket:
        time.sleep(POLL_SECONDS)
        holder = Turn(epic).take(ticket)
    if holder == ticket:
        print(f"turn: {slice_label(epic, ticket)}")
        return
    print(f"wait: {slice_label(epic, holder)} holds the write turn")
    sys.exit(1)


def pr_state(url):
    if not url:
        return None
    result = subprocess.run(["gh", "pr", "view", url, "--json", "state"], capture_output=True, text=True)
    return json.loads(result.stdout)["state"] if result.returncode == 0 else None


def clean(epic, wait):
    while True:
        unmerged = [(row, state) for row in Ledger(epic).slices() if (state := pr_state(row["PR"])) != "MERGED"]
        if not unmerged:
            break
        if not wait or any(state == "CLOSED" or not row["PR"] for row, state in unmerged):
            for row, state in unmerged:
                print(f"{row['ticket']}: {row['PR'] or 'no PR'} is {(state or 'unknown').lower()}")
            print("state kept: not every PR is merged")
            sys.exit(1)
        time.sleep(MERGE_POLL_SECONDS)
    directory = stack_dir()
    for path in [*directory.glob(f"{epic}.*"), *directory.glob(f"{epic}-*")]:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    print(f"stack #{epic} merged: its state is deleted")


def watch(epic, once):
    while True:
        events = watch_once(epic)
        if events is None:
            print("nothing to watch: no started slice is short of ci-green")
            return
        if events or once:
            print("\n".join(events), end="\n" if events else "")
            return
        time.sleep(POLL_SECONDS)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "plan"):
        cmd = sub.add_parser(command)
        cmd.add_argument("--epic", required=True)
        cmd.add_argument("sub_issues", nargs="*")
    record = sub.add_parser("record")
    record.add_argument("epic")
    record.add_argument("ticket")
    for column in ("pane", "branch", "pr", "state"):
        record.add_argument(f"--{column}")
    following = sub.add_parser("next")
    following.add_argument("epic")
    following.add_argument("--default-branch", required=True)
    turn = sub.add_parser("turn")
    turn.add_argument("epic")
    turn.add_argument("ticket")
    turn.add_argument("action", choices=["take", "release"])
    turn.add_argument("--wait", action="store_true")
    watcher = sub.add_parser("watch")
    watcher.add_argument("epic")
    watcher.add_argument("--once", action="store_true")
    cleaner = sub.add_parser("clean")
    cleaner.add_argument("epic")
    cleaner.add_argument("--wait", action="store_true")
    args = parser.parse_args()

    if args.command == "record":
        Ledger(args.epic).record(args.ticket, pane=args.pane, branch=args.branch, PR=args.pr, state=args.state)
        return
    if args.command == "next":
        print(next_slice(args.epic, args.default_branch))
        return
    if args.command == "turn":
        if args.action == "release":
            Turn(args.epic).release(args.ticket)
        else:
            take_turn(args.epic, args.ticket, args.wait)
        return
    if args.command == "watch":
        watch(args.epic, args.once)
        return
    if args.command == "clean":
        clean(args.epic, args.wait)
        return

    epic = load(args.epic)
    problems, order, slices = check_structure([load(p) for p in args.sub_issues])
    if problems:
        print("\n".join(f"- {p}" for p in problems))
        sys.exit(1)

    for position, number in enumerate(order, start=1):
        print(f"{position}. #{number} {slices[number]['issue']['title']}")
    if args.command == "check":
        return
    ledger = stack_dir() / f"{epic['number']}.md"
    if ledger.exists():
        print(f"ledger: {ledger} already exists, left untouched")
        return
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(render_ledger(epic["number"], order, slices))
    print(f"ledger: {ledger}")


if __name__ == "__main__":
    main()
