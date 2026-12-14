# Workflow

How work moves from a ticket to a merged change. Skills read this file for everything about ids, branches, version control and commits.

## Ticket ids

<pattern, e.g. `ABC-<n>`>

## Branches

<pattern, e.g. `ABC-<n>_kebab-case-description`>, off <base branch>.

## Version control

<git, GitButler, jj…>. How to:

- **Session scope**: <list the uncommitted changes this session made, leaving other work alone>
- **Commit**: <commit selected files or hunks to a branch>
- **Push**: <push a branch>
- **Update from base**: <bring the base branch's new commits into the branch>

## Pull requests

- **Review bots**: <bots that review the code (Greptile, Macroscope, CodeRabbit…), or none>
- **Status bots**: <logins whose PR comments only report builds, deploys or translations>

## Commits

<message convention, scope rule, type rules, length limits>

## Lint

<what to run before committing, per workspace>
