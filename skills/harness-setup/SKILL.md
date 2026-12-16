---
name: harness-setup
description: Create or change a project's harness config (tracker.md, workflow.md) and record pointers to the repo's conventions. Use when a skill stops because a config file is missing or conventions.json is broken, or when the user asks to set up or reconfigure the harness for a project ("configura el harness", "set up this project").
---

# harness-setup

Write the project config, agreed with the user, from what the repo already states. Reply to the user in the language they wrote in.

`<harness>` is two levels above this skill's real directory: `realpath` the base directory, then `../..`. Run `python3 <harness>/scripts/harness_config.py` from the checkout for every step below; when it fails on a missing `origin`, stop and relay its message. Every write lands at the path `harness_config.py --target <file>` prints, in this project's config: the repo's own files are read, never written.

## 1. Conventions

Run `harness_config.py --record-detected`. It records a pointer to every tracked repo convention detection settles (PR template, issue templates, commitlint config, contributing guide), relative to the repo root, keeps the answers to past doubts, rebuilds a broken `conventions.json` from scratch, and prints the resulting report. An untracked convention is followed but left unrecorded, since other checkouts lack it.

Handle the report as [`<harness>/docs/repo-conventions.md`](../../docs/repo-conventions.md) says: relay each `warning` once, and ask about each `doubt` that `answers` does not settle, recording the choice with `--record-pointer`.

Done when the report shows no unsettled doubt.

## 2. Files

The files are the ones in `<harness>/config.example/`, `pr-triage.json` aside: it belongs to no project. `harness_config.py <file>` prints each one this project already has, or fails.

- Invoked by a skill that stopped: the file its message named.
- Run directly: the files the user asks for; when they name none, list which exist and ask which to create or change.

Only these files change. The rest stay as they are, even when they look incomplete.

Done when every file to write is named.

## 3. Starting point

Per file:

- **It exists**: start from it and change only what the user asks for.
- **It is new**: offer each other project config that holds it as a starting point (they sit beside this one, `~/.claude/harness/projects/<owner>/<repo>/`), recommending the closest to this repo (same owner, same tracker), or `<harness>/config.example/<file>`.

Done when every file has a starting point.

## 4. Interview

Fill every placeholder, and every value a copied file carries from its project (tracker ids and repos, branch patterns, bots, linters), from the first source that settles it:

1. A repo convention from step 1. Name its pointer in the file instead of restating its rules, and ask nothing it states: with a `commitlint` convention, **Commits** points at it.
2. The environment, assumed out loud: the `origin` for the tracker's repo, existing branch names for the branch pattern, the version-control tool in use (`gitbutler/workspace` branch → GitButler), the linters in the repo's manifests, and the habits the user's `~/.claude/CLAUDE.md` states (version control, commit style).
3. The user, for what is left: run the questions through the `grilling` skill.

Done when no placeholder or other project's value is left.

## 5. Write

Show each file before writing it. When its `--target` path already holds a file, write over it only once the user approves the shown result. Done when every file of step 2 exists at its `--target` path and `harness_config.py <file>` prints that path.

When a skill invoked this one, tell the user it can resume.
