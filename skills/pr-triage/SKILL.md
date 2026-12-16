---
name: pr-triage
description: Rank the PRs awaiting my review, let me pick the ones I review, and have a team of agents review and publish the rest. Use when the user asks to triage or sort their review queue ("qué PRs tengo pendientes", "tria mis PRs", "qué reviso yo y qué la IA", "triage my PRs"), or as the prompt of a loop (`/loop 30m /pr-triage`).
---

# pr-triage

Each run turns the review queue into two piles: the PRs where a human review is worth the user's time, and the rest, which a team of agents reviews and publishes in the user's voice through `pr-review`. The score comes from a script, so the same queue always ranks the same way; the user's pick in the wizard is the only decision.

`SCRIPTS` below is this skill's `scripts/` directory.

## 1. Scan

Run `python3 SCRIPTS/triage.py scan`. With `NO_NEW_PRS`, the run is over: reply with one line saying the queue has nothing new, and nothing else (no notification, no question). An error ends the run the same way, with its message.

Otherwise the first line is `RUN <file>`, and the rest is the report: one numbered **group** per standalone PR or per stack, its score, the recommendation (`TÚ` at or above the threshold, `IA` below), and the reasons.

## 2. Notify

```
osascript -e 'display notification "<n> grupos nuevos · <h> para ti" with title "PR triage" sound name "Glass"'
```

## 3. Report

Show the report to the user in Spanish, as it reads in the script output: one block per group, recommendation first. A group without a local clone cannot go to the AI: say so in its block.

## 4. Wizard

Ask with AskUserQuestion which groups the user reviews; every group left unpicked goes to the AI.

- Up to 4 groups: one multi-select question, one option per group (`[id] repo #n`, score and recommendation in the description), the recommended ones marked `(Recommended)` and listed first.
- More than 4: one single-select question with `Las recomendadas para mí (<ids>)` first and recommended, then `Todas yo`, then `Ninguna, todas a la IA`; any other split comes in through "Other" as group numbers.

Groups without a local clone stay with the user whatever the answer.

Then record it: `python3 SCRIPTS/triage.py record --run <file> --human <ids> --ai <ids>`. From here on, later scans skip these PRs until their head moves.

## 5. Agent review

With no AI groups, the run ends after a one-line summary.

Otherwise fetch the remote once with the version-control tool the repo's config names (its `workflow.md`, resolved by running `python3 <harness>/scripts/harness_config.py workflow.md` in that repo, `<harness>` being two levels above this skill's real directory; when it fails, stop and relay its message) in each repo involved (plain `git fetch origin` in a repo GitButler does not manage, one with no `gitbutler/workspace` branch), so the agents find every head locally without racing on the same fetch. Then:

```
python3 SCRIPTS/triage.py groups --run <file> --ids <ai ids>
```

It checks each PR live before printing it, because the user may answer the wizard long after the scan: a PR that is merged or closed, whose head moved, or whose review is no longer requested of the user is left out, with its reason on stderr. Other people's approvals do not count: the user's review is still worth publishing. Report the dropped PRs to the user; when every PR was dropped, the run ends there.

Otherwise run the Workflow tool with `scriptPath` set to this skill's `workflow/review-team.js` and `args` set to `{"groups": <that JSON, as a value>, "allowApprove": <config>}`, where `allowApprove` is `allow_approve` from the config (default `true`). Each group gets its own team in a clean context: one agent gathers the context, `code-reviewer` reviews (a stack in a single context, so it sees how its PRs fit), and a third writes and publishes through `pr-review`.

The run is done when the workflow returns. Close with one line per PR: number, event (`APPROVE`, `COMMENT`, `NOT_PUBLISHED`), the summary, and the review URL. A group that came back `failed` or `NOT_PUBLISHED` goes back to the user: say which one, and that it is still in their queue. The exception is a PR the publishing agent found merged, closed or with a new head right before submitting: nothing is left to do on it, so say so instead.

## Config

`~/.claude/pr-triage/config.json`, next to the script's state: the queue belongs to no project, so neither does its config. `config.example/pr-triage.json` documents every field. Without the file every field takes its default. The queue spans every repo on GitHub. Local clones are found by their `origin` remote one level under each `clone_roots` directory (default `~/github`); `repos` maps `owner/name` to a clone that lives elsewhere. A repo with no clone scores no proximity and stays with the user. The proximity profile (the paths the user committed to over `profile_since`) is cached per repo for a day in `~/.claude/pr-triage/profiles/`; delete the file to rebuild it.
