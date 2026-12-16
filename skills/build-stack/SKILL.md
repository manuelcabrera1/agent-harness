---
name: build-stack
description: Implement a refined epic as a stack of PRs, one per sub-issue, with each slice's agent visible in herdr. Use when the user asks to build an epic or to implement in a stack ("/build-stack 23", "implementa la épica"), or when /dev or /build hand over an epic.
---

# build-stack

From an epic whose sub-issues carry blocking edges to a planned **stack**: one **slice** per open sub-issue, one branch and one PR each, in topological order. This skill implements; it never designs or merges. Reply to the user in the language they wrote in.

## 1. herdr

When `HERDR_ENV` is empty or unset, reply that `build-stack` runs only inside herdr, so every agent stays visible, and stop. Run this check before anything else: no config, no tracker read, no file written.

## 2. Read

The **config** comes from its resolver: `python3 <harness>/scripts/harness_config.py <file>`, run from the checkout (`<harness>` is two levels above this skill's real directory: `realpath` the base directory, then `../..`), prints the path of `<file>` for this project. When it fails, stop and relay its message. Read its `tracker.md`.

**read** the epic, then every sub-issue it lists, saving each result as JSON in the scratchpad. `stack.py` reads the JSON of the GitHub Issues adapter (`state`, `blockedBy.nodes`); when the tracker's **read** prints anything else, say that `build-stack` needs that adapter and stop. `SCRIPTS` below is this skill's `scripts/` directory.

## 3. Structure

Run `python3 SCRIPTS/stack.py check --epic <epic.json> <sub-issue.json>...`. It ignores closed sub-issues and blocking edges that leave the epic, and prints the slices in order.

When it exits 1, it lists every problem: a **cycle** (naming its tickets) or a missing **evidence ticket** (the sub-issue every other one blocks, directly or not). Whatever its exit code, add every slice without acceptance criteria. When either list is non-empty, relay both, point to `/design` and stop. The structure is design: change no ticket.

## 4. Acceptance criteria

Every decision implementing a slice would force goes to the user before any slice starts; none is taken for granted. Read each slice's acceptance criteria against its ticket, the epic and the other slices, and list the **open decisions**:

- a case the criteria leave undefined (an edge, an empty input, a failure);
- a term that admits two readings;
- two criteria, or a criterion and the epic, that disagree, naming both tickets;
- a criterion with no observable result to test.

A decision the epic or a ticket already answers is closed: cite the line that answers it, and ask nothing.

Settle the open decisions with `grilling`, with one change: every one of them is **Open**, so the **Assumed** list stays empty. Then, for each ticket whose decisions were answered, show its new acceptance criteria, and once the user approves them, **edit** the ticket with them.

Done when no open decision is left in any slice.

## 5. Plan

Run `python3 SCRIPTS/stack.py plan` with the same files. It writes the **ledger**, `~/.claude/stack/<epic>.md`, one `pending` row per slice, and leaves an existing ledger untouched. Show the user the slices in order and the ledger's path.

## 6. Explore

The **notes** are one exploration every slice's agent shares, at `~/.claude/stack/<epic>-notes.md` beside the ledger. When they exist, a past run wrote them: reuse them. Otherwise explore the code the epic touches once and write them: where each slice's change lives, the prior art to copy, the repo's conventions, the commands that test it. Write pointers to files and commands, not their content. Done when every slice can start from the notes without exploring the same ground again.

## 7. Start a slice

The slice is the first `pending` row of the ledger. Name it by what it implements, `#<ticket> <title>`, wherever it appears: its pane, the ledger, the notifications and your messages to the user.

1. **Pane.** When no slice of the ledger has a pane yet, open the epic's tab with `herdr tab create --label "#<epic> <epic title>" --cwd <checkout> --no-focus`: its root pane (`.result.root_pane.pane_id`) hosts the slice. Otherwise split the pane of the last started slice (`.result.agent.pane_id` of `herdr agent get slice-<n>`) with `herdr pane split <pane> --direction down --cwd <checkout> --no-focus` and take `.result.pane.pane_id`. Then `herdr pane rename <pane> "#<ticket> <ticket title>"`.
2. **Agent.** `herdr agent start slice-<ticket> --kind claude --pane <pane>`, then `python3 SCRIPTS/stack.py record <epic> <ticket> --pane slice-<ticket> --state running`.
3. **Brief.** Send it with `herdr agent prompt slice-<ticket> "<brief>" --wait --until working`, so the agent is already at work when the watch first looks. It carries pointers, so the agent reads the source of truth itself.

   ```
   /build #<ticket> in stack mode: slice <k>/<total> of epic #<epic>. Read instead of expecting context: the epic and your ticket in the tracker, the notes ~/.claude/stack/<epic>-notes.md, the ledger ~/.claude/stack/<epic>.md. Base: <branch>. Next: #<next ticket>. Status file: ~/.claude/stack/<epic>-status/<ticket>.md.
   ```

   `<k>/<total>` is the slice's row in the ledger. The base is the branch of the slice below it, or the default branch for the first; with no slice above, the next is `none`.

Done when `slice-<ticket>` is working on its brief and its ledger row reads `running`.

## 8. Watch

The user answers each agent in its pane: its checkpoints and questions are theirs to settle. You keep every started slice in sight: run `python3 SCRIPTS/stack.py watch <epic>` in the background. It records each milestone of a slice's status file in the ledger, raises a herdr notification when an agent waits for the user or a slice is blocked, prints what happened and exits. Each time it exits, tell the user each event in one line and run it again.

Done when every started slice is `ci-green`.
