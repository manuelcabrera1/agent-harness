---
name: build-stack
description: Implement a refined epic as a stack of PRs, one per sub-issue, with each slice's agent visible in herdr. Use when the user asks to build an epic or to implement in a stack ("/build-stack 23", "implementa la épica"), or when /dev or /build hand over an epic.
---

# build-stack

From an epic whose sub-issues carry blocking edges to a **stack** open and green: one **slice** per open sub-issue, one branch and one PR each, in topological order. This skill implements; it never designs or merges. Reply to the user in the language they wrote in.

## 1. herdr

When `HERDR_ENV` is empty or unset, reply that `build-stack` runs only inside herdr, so every agent stays visible, and stop. Run this check before anything else: no config, no tracker read, no file written.

## 2. Read

The **config** comes from its resolver: `python3 <harness>/scripts/harness_config.py <file>`, run from the checkout (`<harness>` is two levels above this skill's real directory: `realpath` the base directory, then `../..`), prints the path of `<file>` for this project. When it fails, stop and relay its message. Read its `tracker.md`.

**read** the epic, then every sub-issue it lists. Save each one in the scratchpad as the JSON `stack.py` takes from any tracker: `{"id", "title", "open", "blocked_by"}`, where `id` is the tracker's id for the ticket as a string with no leading `#` (`"12"`, `"PD-12"`), `open` is false once the ticket is closed or done, and `blocked_by` lists the ids of the tickets blocking it; the epic as `{"id", "title"}`. `SCRIPTS` below is this skill's `scripts/` directory.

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

Run `python3 SCRIPTS/stack.py plan` with the same files, from the checkout, like every `stack.py` command. It writes the **ledger**, `<epic>.md` in the **stack directory**: `stack/` in the checkout's git common dir, one per repo, shared by its worktrees and never committed. The ledger holds one `pending` row per slice; an existing ledger is left untouched. `plan` prints the ledger's absolute path: every path below starts from its directory. Show the user the slices in order and that path.

An existing ledger means a past run stopped: this run **resumes** from it. The ledger is the source of truth for every slice already started: steps 7 and 8 start only what is left and watch what is running.

## 6. Explore

The **notes** are one exploration every slice's agent shares, at `<epic>-notes.md` in the stack directory. When they exist, a past run wrote them: reuse them. Otherwise explore the code the epic touches once and write them: where each slice's change lives, the prior art to copy, the repo's conventions, the commands that test it. Write pointers to files and commands, not their content. Done when every slice can start from the notes without exploring the same ground again.

## 7. Start a slice

Run `python3 SCRIPTS/stack.py next <epic> --default-branch <the repo's default branch>`. It reads the ledger and prints one of:

- `start:` the slice to start, with its `position`, its `base` (the branch of the slice below, or the default branch for the first) and the `next` ticket above it (`none` at the top);
- `wait:` the started slice still short of a pushed PR: a slice starts only once the one below is committed and pushed. Go to step 8;
- `none:` every slice has started. Go to step 8.

Name the slice by what it implements, `#<ticket> <title>`, wherever it appears: its pane, the ledger, the notifications and your messages to the user.

1. **Turn.** Run `python3 SCRIPTS/stack.py turn <epic> <ticket> take --wait` in the background, and go on once it prints `turn:`. The slice now holds the **write turn** (step 8).
2. **Pane.** When no slice of the ledger has a pane yet, open the epic's tab with `herdr tab create --label "#<epic> <epic title>" --cwd <checkout> --no-focus`: its root pane (`.result.root_pane.pane_id`) hosts the slice. Otherwise split the pane of the last started slice (`.result.agent.pane_id` of `herdr agent get slice-<n>`) with `herdr pane split <pane> --direction down --cwd <checkout> --no-focus` and take `.result.pane.pane_id`. Then `herdr pane rename <pane> "#<ticket> <ticket title>"`.
3. **Agent.** `herdr agent start slice-<ticket> --kind claude --pane <pane>`, then `python3 SCRIPTS/stack.py record <epic> <ticket> --pane slice-<ticket> --state running`.
4. **Brief.** Send it with `herdr agent prompt slice-<ticket> "<brief>" --wait --until working`, so the agent is already at work when the watch first looks. It carries pointers, so the agent reads the source of truth itself.

   ```
   /build #<ticket> in stack mode: slice <position> of epic #<epic>. Read instead of expecting context: the epic and your ticket in the tracker, the notes <stack>/<epic>-notes.md, the ledger <stack>/<epic>.md. Base: <base>. Next: <next>. Status file: <stack>/<epic>-status/<ticket>.md.
   ```

   `<stack>` is the stack directory's absolute path, so the agent reaches each file from any directory.

Done when `slice-<ticket>` is working on its brief and its ledger row reads `running`.

## 8. Watch

The user answers each agent in its pane: its checkpoints and questions are theirs to settle. You keep every started slice in sight: run `python3 SCRIPTS/stack.py watch <epic>` in the background. It records each milestone of a slice's status file in the ledger, raises a herdr notification when an agent waits for the user or a slice is blocked, prints what happened and exits. Each time it exits, tell the user each event in one line, run step 7's `next` again, and run `watch` again.

**Write turn.** The slices share one checkout, so one agent writes at a time: the first of the queue in `<epic>-turn.json` in the stack directory. A slice's implementer holds the turn from its start until its PR opens, when `watch` hands it to the next in the queue. A lower slice's `babysit-pr` queues for it before each fix and releases it after pushing, so a fix never mixes with the uncommitted work of the slice above.

**Drift.** A slice whose discussion changes the scope of a ticket above it writes `drift: #<n> <what>` in its status file. `watch` records it in the ledger's `## Drift` section, marks slice #<n> `held` when it has not started, and prints it; `next` waits at a held slice, while the slices below it keep going. For each held slice, write its ticket's new body from the drift and propose that **edit** to the user, in this pane. Once they approve, **edit** the ticket; whether approved or rejected, run `python3 SCRIPTS/stack.py record <epic> <n> --state pending`, so `next` starts it and its agent reads the ticket as it stands. A drift on a slice already started is only reported: tell the user, who settles it in that slice's pane.

When the holder of the turn is gone (its agent has no pane, or `herdr agent start` failed after step 7 took the turn), the queue stops: tell the user who holds it, and once they confirm, run `python3 SCRIPTS/stack.py turn <epic> <ticket> release` for that ticket.

Done when `watch` prints `nothing to watch` and `next` prints `none:`.

## 9. End

`watch` has raised the notification that the stack is open and green. Reply with each slice's PR in stack order, bottom first, and the ledger's path. The stack stays open: merging it is the user's call.

The epic's state lives until the stack merges. Run `python3 SCRIPTS/stack.py clean <epic> --wait` from the checkout in the background, and tell the user it deletes every file of the epic in the stack directory once every PR is merged, and that they can run the same command themselves if this session closes first. When it exits, relay its output: 0 means the state is deleted; 1 names a PR closed without merging, and the state stays.
