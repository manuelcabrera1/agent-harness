# agent-harness

A workflow for coding agents, from the first prompt to an open PR with green CI: a router, five flows, the skills they chain, and one place for the config they share. Built for [Claude Code](https://claude.com/claude-code) skills on top of [mattpocock/skills](https://github.com/mattpocock/skills).

## Why

A skill library leaves the human as the orchestrator: remembering which skill fits, invoking each one, reconciling the config every skill keeps on its own, and reading long reports between steps. This harness takes that role:

- **One entry point.** `/dev <prompt>` reads the prompt, picks the flow and runs it. Every flow can also be invoked directly.
- **Two checkpoints in a build.** The tests are approved before any code exists, and only the review's open decisions come back. Everything else runs on its own.
- **History written at the end.** The implementation stays uncommitted through TDD and review; `commit-split` then writes small single-purpose commits, tests before code.
- **One config.** Where tickets live, their templates, ids, branches, version control and commit conventions: every skill reads the same two files.
- **Overrides that survive updates.** A wrapper reads a third-party skill's `SKILL.md` and lists only its changes, so upstream improvements keep flowing in.

## Flows

```mermaid
flowchart TD
    P(["/dev ‹prompt›"]) --> R{router}
    R --> DS
    R --> EX
    R --> DG
    R --> BD
    R --> BK

    subgraph DS ["/design"]
      G[grilling] --> SZ{epic?}
      SZ -- yes --> SP[spec → epic] --> TK[tickets → subtasks]
      SZ -- no --> CT1[create-ticket]
    end

    subgraph EX ["/explore"]
      AN[answer with evidence]
    end

    subgraph DG ["/diagnose"]
      DB[find the cause] --> RP[failing regression test]
    end

    subgraph BD ["/build"]
      TQ{ticket?} -- no --> MS[mini-spec from the prompt] --> C1
      TQ -- yes --> C1
      C1[/"⏸ acceptance criteria + tests"/] --> IM[TDD, uncommitted]
      IM --> PL[polish] --> RL[review-loop]
      RL --> C2[/"⏸ open decisions"/]
      C2 --> VF[verify · full suite] --> CS[commit-split] --> PR[create-pr · open] --> TS[tracker-sync] --> BS[babysit-pr]
    end

    subgraph BK ["/build-stack"]
      GT[/"⏸ structure + open decisions"/] --> LG[ledger + shared notes]
      LG --> SL[one /build per slice, each in its herdr pane, stacked PRs]
      SL --> EV[evidence slice · whole-stack review, end-to-end tests, evidence PR]
    end

    TQ -- epic --> BK
    RP -- fix now --> BD
    RP -- later --> CT2[create-ticket]
    TK -. new session .-> BK
    CT1 -. new session .-> BD
```

| Flow | From | To |
|---|---|---|
| `/design` | an initiative or a plan | tickets in the tracker; the session ends there |
| `/diagnose` | something broken | the cause and a red regression test, handed to `/build` or left as a ticket |
| `/build` | a ticket or a concrete change | an open PR with green CI; a ticket is created first when there is none; an epic goes to `/build-stack` |
| `/build-stack` | an epic whose sub-issues carry blocking edges, reached from `/dev` or `/build` on an epic | one PR per sub-issue, stacked in blocking order, each slice's agent visible in its own herdr pane; the top PR carries the whole feature's evidence; never merged |
| `/explore` | a bounded question | an answer with `file:line` evidence |

## Skills

| Skill | Kind | Role |
|---|---|---|
| `dev` | own, user-invoked | router |
| `design`, `build`, `build-stack`, `explore` | own | flows |
| `diagnose` | wraps `diagnosing-bugs` | stops at red and hands over |
| `grilling` | takes the place of `grilling` | assumed decisions in one block, at most three open questions per round; every skill that invokes `grilling` (`grill-with-docs`, `wayfinder`, `triage`) gets this version |
| `spec`, `tickets` | wrap `to-spec`, `to-tickets` | publish through the shared tracker config |
| `create-ticket` | own | one ticket from a need, a thread or a closed design |
| `harness-setup` | own | writes a project's config from what the repo states, another project's config or `config.example/`, interviewing only for the rest; offered by every skill that stops on missing config |
| `commit-split` | own | uncommitted work → single-purpose commits |
| `polish` | own | prunes comments to the why and simplifies (KISS, YAGNI) without changing behaviour, before the review |
| `review-loop` | own | review with a fresh `code-reviewer` agent, minimal fixes, only decisions come back |
| `pr-review` | own | review a teammate's PR in Conventional Comments |
| `pr-triage` | own | ranks the PRs awaiting my review with a script, lets me pick mine and hands the rest to one agent team per PR or stack, which reviews and publishes through `pr-review` |
| `create-pr` | own | PR from the branch's commits and a template, with complexity, a merge-risk traffic light, how it was verified, before/after evidence (output, diagrams, screenshots) only when the diff calls for it, and a review guide published as a pull request artifact when the PR is too large for its body |
| `tracker-sync` | own | writes the session's decisions back to its tickets, last step of `build` |
| `babysit-pr` | wraps `babysit-pr` | watches the PR through CI and review, last step of `build`, in an agent of its own pane inside herdr; fixes bots' findings on its own, and drafts every reply to a teammate for my approval |

`agents/code-reviewer.md` is the reviewer `review-loop`, `pr-review` and `pr-triage`'s agent teams dispatch.

`build` also invokes `tdd` (mattpocock), which is not part of this repo.

## Install

1. Install [mattpocock/skills](https://github.com/mattpocock/skills) and the `babysit-pr` skill of [t3dotgg/tstack](https://github.com/t3dotgg/tstack) with `npx skills`, so they live in `~/.agents/skills/`. The wrappers read them from there.
2. Link this repo's skills and agent:

   ```bash
   for s in skills/*; do ln -s "$PWD/$s" ~/.claude/skills/; done
   ln -s "$PWD/agents/code-reviewer.md" ~/.claude/agents/
   ```

3. `build-stack` runs only inside [herdr](https://herdr.dev), where each slice's agent gets a visible pane: install it and start Claude Code from a herdr pane before invoking `/build-stack`.
4. Unlink from `~/.claude/skills/` the skills a wrapper replaces (`diagnosing-bugs`, `grilling`, `to-spec`, `to-tickets`, `babysit-pr`; linking this repo's `grilling` or `babysit-pr` takes its place) and the ones a flow replaces (`implement`, `code-review`, `ask-matt`), so they do not compete for the same prompts. They stay in `~/.agents/skills/` for the wrappers to read.

## Configure

Config lives outside the repo, in the **project config**, `~/.claude/harness/projects/<owner>/<repo>/`: everything a skill reads for one project, from its tracker, ids and branches to its version control, commits, bots and linters. It is named by the **project key**, the `owner/repo` of the checkout's `origin` remote in lowercase, so linked worktrees and fresh clones find it.

The project config is the only layer ([ADR 0003](docs/adr/0003-config-per-project-only.md)). Projects that share habits repeat them, and the habits you keep everywhere, such as version control, commit style or tone, live in your `~/.claude/CLAUDE.md`, which Claude Code loads in every project. Where the project config and `CLAUDE.md` disagree, the project config wins. Run `/harness-setup` in a checkout to create or change them: it records pointers to the repo's conventions, starts from another project's config or `config.example/`, and asks only for what is left.

| File | Holds |
|---|---|
| `tracker.md` | the tracker adapter (operations: create, create child, block, start, read, edit…), status lifecycle, title and body templates |
| `workflow.md` | ticket id and branch patterns, version-control commands, commit conventions, linters |
| `conventions.json` | pointers to the repo conventions and answers to past doubts about them, written by `harness_config.py --record-detected`, `--record-pointer` and `--record-answer` |

Skills read these files through `scripts/harness_config.py <file>`, which prints its path for the current checkout. When the project config lacks the file, or the checkout has no `origin`, it fails naming the file and the project key and offering `harness-setup`, and the skill stops, so a skill never reads another project's config. Skills from mattpocock that read `docs/agents/issue-tracker.md` (`wayfinder`, `triage`) can share the same file through a symlink.

`pr-triage` ranks your review queue across every repo, so its config belongs to no project: it lives next to its state, in `~/.claude/pr-triage/config.json`, and `config.example/pr-triage.json` documents every field.

**Repo conventions** rank above the project config: the repo's PR template, issue templates, commitlint config and `CONTRIBUTING.md`, tracked or not. `harness_config.py --conventions` finds them live, and skills follow them: commitlint validates commit messages in place of `workflow.md`'s commit rules, `create-ticket` writes GitHub issues to the repo's issue template, and `build`, `create-pr` and `review-loop` read `CONTRIBUTING.md`. When a recorded pointer disagrees with the files, several candidates exist, a convention clashes with a config file, or a rule reads more than one way, the skill stops and asks, then offers to record the answer. [docs/repo-conventions.md](docs/repo-conventions.md) has the details.

`create-pr` keeps its preferences, core template and fragments complete in the project config's `create-pr/` and runs a setup interview the first time. The repo's PR template, when there is one, is the core of every PR body.

## Credits

- [mattpocock/skills](https://github.com/mattpocock/skills): the skills this harness wraps and builds on.
- [t3dotgg/tstack](https://github.com/t3dotgg/tstack) (MIT): the `babysit-pr` skill and its `pr-wait` script, which this harness's `babysit-pr` wraps.
- [CodelyTV/agent-harness](https://github.com/CodelyTV/agent-harness) (MIT): `create-pr`'s evidence references (`references/architecture-diagrams.md`, `references/visual-evidence.md`) are adapted from its `create-pull-request` skill.
