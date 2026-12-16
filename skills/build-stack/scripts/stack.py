#!/usr/bin/env python3
"""Order an epic's slices, check the stack's structure and write its ledger.

  stack.py check --epic <epic.json> <sub-issue.json>...   print the slices in order
  stack.py plan  --epic <epic.json> <sub-issue.json>...   the same, and write ~/.claude/stack/<epic>.md

Each file is the JSON the tracker's **read** operation prints. Both exit 1, listing every problem,
when the structure fails. An existing ledger is never overwritten.
"""

import argparse
import heapq
import json
import sys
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


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "plan"):
        cmd = sub.add_parser(command)
        cmd.add_argument("--epic", required=True)
        cmd.add_argument("sub_issues", nargs="*")
    args = parser.parse_args()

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
