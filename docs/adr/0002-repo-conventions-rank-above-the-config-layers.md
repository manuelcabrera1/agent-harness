# Repo conventions rank above the config layers, referenced and never copied

A repo the harness works in often states its own contribution rules: a PR template, issue templates, commitlint rules, a contributing guide. These **repo conventions** rank above the project config, which ranks above the global config. A skill detects them live at their known paths, untracked ones included, and the project config records a pointer to each, relative to the repo root, along with the answers to any doubt. A skill stops and asks whenever detection and pointer disagree, several candidates exist, a convention clashes with a config layer, or a rule reads more than one way, because a wrong guess here spoils every PR and commit that follows.

## Considered Options

- **Copying the conventions into the project config**, as the first version of #5 did for commitlint. Rejected: a copy drifts as soon as the repo changes its rules.
- **The project config overriding the repo.** Rejected: a team's rules should win in its own repo. A personal deviation is a doubt to ask about, not a silent override.
- **Pointers written only by `harness-setup`.** Rejected: a convention added after setup would go unseen until setup runs again.

## Consequences

- Untracked convention files count, ranked below tracked ones, with a warning that linked worktrees and fresh clones lack them.
- When commitlint config exists, it validates commit messages in place of the commit rules in `workflow.md`.
