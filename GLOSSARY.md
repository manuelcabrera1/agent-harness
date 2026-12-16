# agent-harness

A workflow for coding agents: the flows, the skills they chain and the config those skills share.

## Config

**Global config**:
The personal config that applies in every project, unless a project config file of the same name replaces it.
_Avoid_: harness config, user config, defaults

**Project config**:
The untracked config of one project, kept outside its repo. Each of its files replaces the global config file of the same name.
_Avoid_: repo config, local config, `.config`

**Project key**:
The `owner/repo` of a checkout's `origin` remote, which names its project config.
_Avoid_: repo id, project name, repo path

**Repo convention**:
A contribution rule a repo states in its own files, such as its PR template, issue templates, commit rules or contributing guide. It ranks above the project config and the global config.
_Avoid_: repo config, team config

**Adapter**:
The part of a project's tracker config that says how that tracker performs each ticket operation.
_Avoid_: driver, integration, connector
