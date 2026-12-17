# Flows delegate closed steps to subagents and long or interactive ones to agents

`build` used to run every step in the orchestrator except the review, so a single build filled the orchestrator's context window with test output, CI logs and diffs that no later step needed.

A flow's orchestrator hands a step to a **subagent** when the step is closed: it needs neither the user nor the conversation, and ends with a report in a fixed format. A step that runs long or needs the user goes to an **agent**, a session of its own in a herdr pane, where the user answers it directly; without herdr, that step stays in the orchestrator. Checkpoints stay in the orchestrator, and so does `tracker-sync`, which reads every decision from the transcript. Context travels through a **handoff file** that the brief points to, as `build-stack` already briefs its slices.

Verification and publishing are closed, so they go to a subagent. `babysit-pr` watches a PR for days and asks the user before each reply to a teammate, so it goes to an agent. Implementation follows once the handoff has proven itself.

## Considered Options

- **Delegate every step.** Rejected: checkpoints need the user, and `tracker-sync` needs the transcript.
- **A subagent for every step, returning for each question.** Rejected for long, interactive steps: the orchestrator relays every question and must stay open as long as the step runs.
- **Pass the context inside the prompt.** Rejected: the next subagent or agent cannot reuse it, and no one can read it again afterwards.
- **A dedicated file in `agents/` per step, like `code-reviewer`.** Deferred: the steps are already skills, and a general-purpose subagent with a brief is enough until a step needs a tighter contract.

## Consequences

- A subagent that hits something only the user can settle stops and returns it, and the orchestrator asks the user.
- Subagents cannot start subagents, so `review-loop`, which dispatches `code-reviewer`, stays in the orchestrator, or runs in an agent.
- A step given to an agent outlives the orchestrator's session, and the user follows it in its pane.
