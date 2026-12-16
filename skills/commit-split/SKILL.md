---
name: commit-split
description: Turn this session's finished, uncommitted work into a history of small single-purpose commits, test before implementation, on the session's branch.
---

# commit-split

The implementation was written without committing; this skill writes the history. Each commit carries **one purpose** a reviewer can read on its own: the history tells the final design, never the path to it (no "address review", no "fix typo in previous commit").

The **config** comes from its resolver: `python3 <harness>/scripts/harness_config.py <file>`, run from the checkout (`<harness>` is two levels above this skill's real directory: `realpath` the base directory, then `../..`), prints the path of `<file>` for this project. When it fails, stop and relay its message. Its `workflow.md` says which version-control tool to use and how, the branch pattern, the commit conventions and the linters. **Repo conventions** rank above that config: `harness_config.py --conventions` reports them, and [`<harness>/docs/repo-conventions.md`](../../docs/repo-conventions.md) says how to use them and when a doubt stops you.

## 1. Scope

List the uncommitted changes as `workflow.md`'s **Session scope** says. Take only the files and hunks this session changed; when a change's ownership is unclear, ask.

The branch is the session's: the one it already uses, or one named after the ticket with the **Branches** pattern.

## 2. Lint

Run the linters from `workflow.md` in every workspace the change touches, so their edits land inside the commits rather than after them. List the changes again afterwards: ids may have changed.

## 3. Plan

Group the changes into **units**: one behaviour, one refactor, one config change. Order them so each builds on the ones before:

1. Prefactors, making the change easy.
2. Per behaviour: its tests, then the code that turns them green. The test commit always comes first: the history shows red before green.
3. Translations, tooling, dependencies, config.

Messages follow the repo's `commitlint` convention when it has one, in place of `workflow.md`'s **Commits**: validate each message before committing by piping it to `npx --no-install commitlint` from the repo root, and rewrite it until it exits 0. When commitlint cannot run there, follow the rules its config states. Without that convention, messages follow `workflow.md`'s **Commits**.

A hunk that mixes two units cannot always be split by the tool: isolate the lines of the first unit with a temporary edit, commit, then restore the rest.

The review already approved the content: commit straight away.

## 4. Commit

Commit the units oldest first, each with only its own changes, as `workflow.md`'s **Commit** says.

Done when every change in scope is committed and nothing of the session is left uncommitted. Reply with the commits, oldest first, one line each.
