#!/usr/bin/env python3
"""Order an epic's slices, check the stack's structure and write its ledger.

  stack.py check --epic <epic.json> <sub-issue.json>...   print the slices in order
  stack.py plan  --epic <epic.json> <sub-issue.json>...   the same, and write ~/.claude/stack/<epic>.md
  stack.py record <epic> <ticket> [--pane] [--branch] [--pr] [--state]   update one slice's row
  stack.py watch <epic> [--once]   watch every started slice until something happens

Each file is the JSON the tracker's **read** operation prints. check and plan exit 1, listing every
problem, when the structure fails. An existing ledger is never overwritten.

watch reads each started slice's agent (`herdr agent get slice-<n>`) and its status file,
~/.claude/stack/<epic>-status/<n>.md (`branch:`, `pr:`, `state:` or `blocked:` lines). It records
every milestone in the ledger, raises a herdr notification named after the slice's ticket when an
agent settles with nothing to report or a slice is blocked, prints each event and exits. Once a
slice's PR is open its agent settles on every CI event, so only herdr's question UI counts then.
"""

import argparse
import heapq
import json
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

| order | ticket | blocked by | state | pane | branch | PR | CI |
|---|---|---|---|---|---|---|---|
"""


def render_ledger(epic, order, slices):
    rows = []
    for position, number in enumerate(order, start=1):
        issue = slices[number]["issue"]
        blocked = ", ".join(f"#{b}" for b in sorted(slices[number]["blockers"])) or "-"
        rows.append(f"| {position} | #{number} {issue['title']} | {blocked} | pending | | | | |")
    return LEDGER_HEADER.format(epic=epic) + "\n".join(rows) + "\n"


def check_structure(issues):
    open_issues = [i for i in issues if i["state"] == "OPEN"]
    numbers = {i["number"] for i in open_issues}
    slices = {i["number"]: {"issue": i, "blockers": blockers(i) & numbers} for i in open_issues}
    problems = [f"cycle: {', '.join(f'#{n}' for n in c)}" for c in cycles(slices)]
    if not has_evidence_ticket(slices):
        problems.append("no evidence ticket: no sub-issue is blocked by every other one")
    return problems, topological_order(slices), slices


COLUMNS = ["order", "ticket", "blocked by", "state", "pane", "branch", "PR", "CI"]
SETTLED = {"idle", "done", "blocked"}
POLL_SECONDS = 15


def ticket_number(cell):
    return cell.split(" ", 1)[0].lstrip("#")


def stack_dir():
    return Path.home() / ".claude" / "stack"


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

    def record(self, ticket, **values):
        index = self._index(ticket)
        if index is None:
            raise SystemExit(f"stack.py: #{ticket} is not in {self.path}")
        row = dict(zip(COLUMNS, self._cells(self.lines[index])))
        row.update({k: v for k, v in values.items() if v is not None})
        self.lines[index] = "|" + "|".join(f" {row[c]} " if row[c] else " " for c in COLUMNS) + "|"
        self.path.write_text("\n".join(self.lines) + "\n")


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
    watched = [row for row in ledger.slices() if row["pane"] and row["state"] != "ci-green"]
    if not watched:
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
            ledger.record(ticket, state=state, branch=status.get("branch"), PR=status.get("pr"))
            if state == "blocked":
                reason = status.get("blocked", "")
                events.append(f"{label} is blocked: {reason}".rstrip(": "))
                notify(f"{label} is blocked", reason)
            else:
                events.append(f"{label}: {state} {status.get('pr', '')}".rstrip())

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
    watcher = sub.add_parser("watch")
    watcher.add_argument("epic")
    watcher.add_argument("--once", action="store_true")
    args = parser.parse_args()

    if args.command == "record":
        Ledger(args.epic).record(args.ticket, pane=args.pane, branch=args.branch, PR=args.pr, state=args.state)
        return
    if args.command == "watch":
        watch(args.epic, args.once)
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
    ledger = Path.home() / ".claude" / "stack" / f"{epic['number']}.md"
    if ledger.exists():
        print(f"ledger: {ledger} already exists, left untouched")
        return
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(render_ledger(epic["number"], order, slices))
    print(f"ledger: {ledger}")


if __name__ == "__main__":
    main()
