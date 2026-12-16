# Project config lives outside the repo, keyed by `origin`

> The global layer below is superseded by [ADR 0003](0003-config-per-project-only.md): config now lives per project only.

Skills used to read one `.config/` next to the harness itself, so every repo got one team's tracker and conventions, including this repo. Config is now layered: a global config in `~/.claude/harness/`, and a project config in `~/.claude/harness/projects/<owner>/<repo>/`, named by the `origin` remote. Each project file replaces the global file of the same name, and a skill never reads another project's config: when a file it needs is missing, it stops and offers `harness-setup`.

## Considered Options

- **`<repo>/.claude/harness/`**, where `create-pr` used to read its repo preferences. Rejected: an untracked file there is missing from every linked worktree, its safety depends on each repo ignoring it, and a fresh clone loses it.
- **Merging global and project files section by section.** Rejected: skills would have to merge markdown, which is easy to get wrong. A project file is therefore complete, even where it repeats the global one.

## Consequences

- A checkout with no `origin` has no project config.
- A fork reads the config of its `origin`, not its upstream.
