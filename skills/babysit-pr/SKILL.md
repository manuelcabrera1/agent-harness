---
name: babysit-pr
description: Watch a pull request through CI and review until it is ready to merge, fixing CI failures and the valid comments of bots and teammates. Use when the user asks to monitor, watch or babysit a PR ("vigila la PR"), or when /build has opened one.
---

# babysit-pr

Read `~/.agents/skills/babysit-pr/SKILL.md` and follow it, with the changes below. Where they disagree, these win. Reply to the user in the language they wrote in.

The **config** comes from its resolver: `python3 <harness>/scripts/harness_config.py <file>`, run from the checkout (`<harness>` is two levels above this skill's real directory: `realpath` the base directory, then `../..`), prints the path of `<file>` for this project. When it fails, stop and relay its message. Read its `workflow.md` for version control, commits and the repo's **review bots** and **status bots**.

## Waiting

- The watcher is `~/.agents/skills/babysit-pr/scripts/pr-wait`, by that absolute path. T3 Code does not apply.
- With no review bot in `workflow.md`, wait with `--until green`: `ready` waits for Greptile or Macroscope and never ends without them. When `green` exits 0, check the merge gate; when only the teammates are missing, start `pr-wait --until any-change`, so their next comment, review or base move wakes you.
- A comment from a status bot is a status report: it needs no action.

## Merge gate

The PR is **ready** when, on the current head:

- the required checks are green,
- no review thread is unresolved,
- `reviewDecision` is `APPROVED`,
- the merge state is neither BEHIND nor DIRTY.

The green line of `pr-wait` counts the unresolved threads; `gh pr view <n> --json isDraft,reviewDecision,mergeStateStatus` gives the rest. While the PR is a draft, teammates do not review it: once its checks are green, tell the user the draft is waiting for them to mark it ready, and keep watching.

## Two kinds of reviewer

A **bot** is a review bot from `workflow.md` or any login GitHub marks as a bot. A **teammate** is anyone else. Both get the upstream **verify** first: check the claim at its cited line before touching code. What follows differs, because a teammate's comment is addressed to the user.

**Bots**, as upstream: fix the real findings, and reply to a false positive with its reason and resolve the thread. Publish without asking.

**Teammates**:

| The comment | You |
|---|---|
| holds, and the fix keeps every exported name, signature, type and the intended behaviour, in at most ~10 lines besides its test | fix it, then draft a reply naming the commit |
| holds, and the fix is bigger | ask the user, with the ways out and your recommendation first |
| does not hold, or asks for more than the PR's goal | draft a reply with the reason and its evidence (`file:line`, a test, an output) |
| asks a question | draft the answer |

Show each draft with the teammate's comment above it, and ask with the AskUserQuestion tool: publish, edit or drop. Publish only on the user's go. The thread stays open: the teammate who opened it resolves it.

## Replies

Write every reply in the voice of `pr-review`: read its step 6 (`pr-review/SKILL.md`, a sibling of this skill) and take the voice file, the writing rules and the closing disclaimer, without the Conventional Comments label. A reply says what changed and where, or why not, in two or three sentences.

- A thread reply: `gh api repos/<owner>/<repo>/pulls/<n>/comments/<comment-id>/replies -f body=<reply>`.
- A review body or a top-level comment: `gh pr comment <n> --body <reply>`, quoting the line it answers.
- Resolving a bot's thread: the `resolveReviewThread` GraphQL mutation with the thread id.

## Fixes and the base branch

- Before committing a fix, run the tests of the files it touches, typecheck and the lint `workflow.md` names. Commit it as a new commit on the PR's branch, with its message written and validated as `commit-split`'s **Plan** says (the repo's commitlint before `workflow.md`'s **Commits**), using `workflow.md`'s **Commit** command, and push with its **Push**.
- Update the branch from its base with `workflow.md`'s **Update from base**. It rebases every applied branch: when the workspace holds branches other than this PR's, ask the user first.

## In a stack

When `build` runs in stack mode, it names the epic, the slice's ticket, the ledger and the slice's status file. Each time the required checks turn green on the head, set `state: ci-green` in that status file, keeping its other lines: `build-stack` reads it to follow the stack.

The slices share one checkout, so every write of a fix waits for the **write turn**, with `STACK` standing for `python3 <harness>/skills/build-stack/scripts/stack.py`:

1. Before the first edit of a fix, run `STACK turn <epic> <ticket> take --wait`. It returns once the turn is yours, after the implementer above has committed and pushed.
2. Fix, test and commit as **Fixes and the base branch** says. GitButler restacks the branches above onto your commit.
3. Their CI will run again: in the status file of each slice above yours, `<epic>-status/<ticket>.md` beside the ledger your brief names, set `state: pr-open`, so the stack is not reported green before that CI ends. The slices above are the rows below yours in the ledger.
4. Push this branch, then each branch above it, bottom first, with `but push <branch> --with-force`: the restack rewrote their commits. Their names are the `branch` column of those ledger rows.
5. Run `STACK turn <epic> <ticket> release`.

Done when the fix and the restacked branches above are pushed, their slices read `pr-open` and the turn is released.
