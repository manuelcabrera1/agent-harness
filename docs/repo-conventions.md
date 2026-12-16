# Repo conventions

How a skill follows the contribution rules a repo states in its own files, as [ADR 0002](adr/0002-repo-conventions-rank-above-the-config-layers.md) records. The order is **repo conventions > project config > the user's `~/.claude/CLAUDE.md`** ([ADR 0003](adr/0003-config-per-project-only.md)): each source wins over the ones after it where both state a rule for the same thing.

## Detect

Run `python3 <harness>/scripts/harness_config.py --conventions` from the checkout. It prints JSON:

- `conventions` maps each kind found (`pr-template`, `issue-templates`, `commitlint`, `contributing`) to its `path` relative to `root`, whether it is `tracked`, its `candidates` on disk and the `pointer` recorded in the project config. A kind it leaves out does not exist in this repo.
- `answers` holds the answers to past doubts, keyed by their question.

When it fails naming a broken `conventions.json`, that is a doubt: relay the message and ask whether to rebuild the file from detection with `harness-setup` (recommended) or to fix it by hand.

An entry with a `warning` uses an untracked file, chosen only because no tracked one exists. Relay the warning to the user once, then use the file.

## Doubts

A wrong guess about a convention spoils every commit and PR after it, so each **doubt** stops the skill with a question: the options, your recommendation first. A doubt whose answer is already in `answers` is settled: follow the answer.

- **Pointer**: the entry has `doubt: "pointer"` and no `path`. The recorded pointer names a file the checkout lacks; offer each candidate, or none.
- **Candidates**: the entry has `doubt: "candidates"` and no `path`. Several files share the top rank; offer each.
- **Clash**: a convention and a config file (`workflow.md`, `tracker.md`, `create-pr`'s preferences) state different rules for the same thing. Two clashes are settled for good: commitlint config replaces `workflow.md`'s **Commits**, and the repo's PR template replaces `create-pr`'s template core.
- **Ambiguity**: a rule reads more than one way.

## Record

After the user answers, offer to record the answer in the project config so the doubt is not asked again:

- A choice of file: `harness_config.py --record-pointer <kind> <path>`, the path as a candidate lists it; `none` drops the pointer.
- Anything else: `harness_config.py --record-answer "<question>" "<answer>"`, the question naming the files and the rules involved.
