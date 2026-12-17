# agent-harness

A workflow for coding agents: the flows, the skills they chain and the config those skills share.

## Config

**Project config**:
The untracked config of one project, kept outside its repo, and the harness's only config layer. Habits kept in every project live in the user's `~/.claude/CLAUDE.md`, which the project config overrides where they disagree.
_Avoid_: global config, repo config, local config, `.config`

**Project key**:
The `owner/repo` of a checkout's `origin` remote, which names its project config.
_Avoid_: repo id, project name, repo path

**Repo convention**:
A contribution rule a repo states in its own files, such as its PR template, issue templates, commit rules or contributing guide. It ranks above the project config.
_Avoid_: repo config, team config

**Adapter**:
The part of a project's tracker config that says how that tracker performs each ticket operation.
_Avoid_: driver, integration, connector

## Flows

**Orchestrator**:
The session that runs a flow, such as `build`: it holds the user's checkpoints and the conversation, and hands steps to subagents or agents.
_Avoid_: main agent, parent agent

**Subagent**:
A worker the orchestrator starts with the `Agent` tool for a closed task: it cannot talk to the user or start subagents of its own, and it ends by returning its report.
_Avoid_: agent, helper

**Agent**:
A full Claude session of its own, such as one in a herdr pane: the user talks to it there, it can start subagents, and it outlives the orchestrator. It reports to other agents through files or messages.
_Avoid_: subagent, worker

**Handoff file**:
A markdown file the orchestrator writes for a subagent with everything a step needs that the subagent cannot read elsewhere: the ticket, the intent, the approved criteria and decisions, the session's files. The subagent's brief points to it instead of carrying its content.
_Avoid_: context dump, brief, summary
