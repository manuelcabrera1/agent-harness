# Tracker

The single source of truth for where tickets live and what they look like. Skills ask for an **operation** (below); this file says how the tracker performs it. Swapping trackers means rewriting the Adapter section and nothing else.

Write every ticket title and body in <language>, whatever the source language.

## Adapter: <tracker>

Operate through <the tracker's MCP tools or CLI>.

|              |                                  |
| ------------ | -------------------------------- |
| Backlog      | <list / project / board and id>  |
| Other lists  | <lists a ticket is also added to, if any> |
| Tags         | <default tags>                   |
| Assignee     | <default assignee>               |

### Operations

Fill in how your tracker performs each one. Skills only ever name these.

| Operation | How |
|---|---|
| **create** | <create a ticket in the backlog, status for work to do later> |
| **create child** | <create a ticket under a parent> |
| **block** | <mark a ticket as blocked by another> |
| **start** | <move to in progress, add to the current sprint/iteration> |
| **read** | <read a ticket with its full body> |
| **edit** | <replace a ticket's body> |
| **comment** | <comment on a ticket> |
| **move** | <change status> |
| **list** | <list tickets, paginating to the end> |
| **search** | <free-text search> |

### Status lifecycle

| Moment | Status |
|---|---|
| Created from a design, to be done later | <to-do> |
| Work starts on it | **start** → <in progress> |

Triage roles used by mattpocock/skills (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`) map to: <statuses or labels>. When a skill says "publish to the issue tracker", that is **create**.

## Adapter example: GitHub Issues

A filled-in adapter to copy in place of the one above when tickets live in the repo's own issues.

Operate through `gh` on `<owner>/<repo>`, the project key: pass `-R <owner>/<repo>` to every call. Pull requests link their ticket with `Closes #<n>`.

|              |                                       |
| ------------ | ------------------------------------- |
| Backlog      | the repo's issues                     |
| Other lists  | none: no projects, milestones or sprints |
| Labels       | `to-do` and `in-progress` carry the status; `enhancement` or `bug` for the type |
| Assignee     | none by default; `@me` when the user asks |

The status labels must exist: create them once with `gh label create to-do` and `gh label create in-progress`.

### Ids

An issue's id is `#<n>`, its number. Every `gh issue` command takes the bare number or the issue URL. The URL is the `url` field of `gh issue view --json url`.

### Operations

| Operation | How |
|---|---|
| **create** | `gh issue create --title <title> --body-file <file> --label to-do`, plus `--label enhancement` or `--label bug` for the ticket's type. The command prints the new issue's URL. |
| **create child** | **create** plus `--parent <parent number>`: a native sub-issue. |
| **block** | `gh issue edit <n> --add-blocked-by <blocker number>`: a native "blocked by" dependency. Read edges back with `gh issue view <n> --json blockedBy,blocking`. |
| **start** | `gh issue edit <n> --add-label in-progress --remove-label to-do`. No sprint. |
| **read** | `gh issue view <n> --json number,title,body,labels,state,url,parent,subIssues,blockedBy,blocking,comments`. `subIssues`, `blockedBy` and `blocking` hold their issues under `nodes`. |
| **edit** | `gh issue edit <n> --body-file <file>` with the full new body: it replaces, it does not patch. `--title` renames. |
| **comment** | `gh issue comment <n> --body-file <file>`. Comments are read with **read**. |
| **move** | Swap the status label with `--add-label` / `--remove-label`. Done is `gh issue close <n>`; a merged PR with `Closes #<n>` closes it on its own. |
| **list** | `gh issue list --state open --limit 1000 --json number,title,labels`; add `--label <status>` to filter by status. When 1000 come back, run it again with a higher `--limit`. |
| **search** | `gh issue list --state all --search "<text>" --json number,title,state,url`. |

### Status lifecycle

| Moment | Status |
|---|---|
| Created from a design, to be done later | open, `to-do` |
| Work starts on it | **start** → open, `in-progress` |
| Its PR merges | closed |

Triage roles map onto labels: `needs-triage` and `needs-info` → no status label, `ready-for-agent` and `ready-for-human` → `to-do`, `wontfix` → closed as not planned (`gh issue close <n> --reason "not planned"`). When a skill says "publish to the issue tracker", that is **create**.

## Team convention

### Title

<prefix, verb form, length limit>

### Ticket body

Used for loose tickets and for the subtasks of an epic. It must carry acceptance criteria: `/build` consumes them.

```markdown
## <Problem / context>
## <Solution>
## <Acceptance criteria>
- [ ] <observable behaviour>
## <Related resources>
```

### Epic body

Used for the parent ticket of an initiative; the spec is this body. It carries the sections of mattpocock's `to-spec` template under your own headings.

```markdown
## <Problem>
## <Solution>
## <User stories>
## <Implementation decisions>
## <Testing decisions>
## <Out of scope>
## <Related resources>
```

### Writing rules

<length, tone, formatting>

## Source follow-up

When a ticket was created from a chat thread, the reply posted in that thread is exactly:

```
<message> → <ticket URL>
```
