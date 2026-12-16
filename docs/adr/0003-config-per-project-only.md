# Config lives per project only, with no global layer

Supersedes the global layer of [ADR 0001](0001-project-config-outside-the-repo-keyed-by-origin.md). The harness keeps every config file in the project config, `~/.claude/harness/projects/<owner>/<repo>/`, even where projects repeat each other, and the resolver never falls back to `~/.claude/harness/`. Personal habits that hold in every project (version control, commit style, tone) live in the user's `~/.claude/CLAUDE.md`, which Claude Code already loads everywhere. Precedence is **repo conventions > project config > the user's `CLAUDE.md`**.

The global layer only duplicated `CLAUDE.md`, and it hid a missing project file behind a silent fallback: a project without its own `workflow.md` ran on habits written for another. None of the harnesses this one learns from keeps a global config layer: noodle had one (`~/.noodle/skills`, `~/.noodle/projects/<name>/`) and removed it, and mattpocock/skills declines one (#731, #1314) and sends personal habits to the user's `CLAUDE.md`.

## Considered Options

- **Keep the global layer as a fallback.** Rejected: it repeats `CLAUDE.md`, and a project missing a file silently borrows another project's habits instead of stopping.
- **Merge global and project files.** Already rejected in ADR 0001: skills would have to merge markdown.

## Consequences

- A project repeats what it shares with others; setting up a new project copies its files from `config.example/` or from a sibling project.
- A file missing from the project config stops the skill, naming the file and the project key.
- `pr-triage` ranks the review queue across every repo, so its config belongs to no project: it lives next to its state, in `~/.claude/pr-triage/config.json`.
- A project key whose `origin` path has an empty, `.` or `..` segment is refused, so no `origin` can point the resolver outside `~/.claude/harness/projects/`.
