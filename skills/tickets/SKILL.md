---
name: tickets
description: Break an epic or spec into tracer-bullet subtasks with blocking edges and publish them under it. Use after `spec` creates an epic, or when the user asks to split work into tickets ("divide en tickets", "desglosa la épica").
---

# tickets

Read `~/.agents/skills/to-tickets/SKILL.md` and follow it, with the changes below. Where they disagree, these win.

The **config** comes from its resolver: `python3 <harness>/scripts/harness_config.py <file>`, run from the checkout (`<harness>` is two levels above this skill's real directory: `realpath` the base directory, then `../..`), prints the path of `<file>` for this project. When it fails, stop and relay its message.

- **Tracker**: it is described in the config's `tracker.md`; read it in place of running `/setup-matt-pocock-skills`.
- **Source (step 1)**: the epic from this session, or the ticket id the user passes, read with **read**.
- **Evidence ticket (end of step 3)**: when the source is an epic (its body follows the config's **Epic body**, or `spec` created it) and the breakdown has two or more tickets, append an **integration and evidence** ticket, blocked by every other ticket. Intermediate tickets only prove they break nothing; this one proves the whole feature, and its PR tops the stack. Its body asks for:
  - end-to-end tests of the whole flow;
  - switching the feature on (its flag, or the wiring held back until the top);
  - visual evidence of the feature on its PR;
  - a review of the whole stack's diff.
- **Quiz (step 4)**: this is the checkpoint that approves the tickets. Show the breakdown as a numbered list (title, blocked by, what it delivers), the evidence ticket last, and ask the three questions in one message. The evidence ticket is reshaped or dropped like any other; when the user drops tickets, its blockers shrink to the ones that remain, and it goes when a single ticket remains.
- **Publish (step 5)**: for each approved ticket, blockers first, **create child** under the epic with the config's **Ticket body**, in the config's language: `What to build` becomes the solution, the acceptance criteria keep their own section, and the context is one sentence pointing at the epic. Then **block** each ticket on its blockers. Create without further confirmation: step 4 approved them.

Done when every approved ticket exists under the epic with its blocking edges, the evidence ticket, when kept, blocked by every other sub-issue. Reply with one line per ticket: link named by its title, its id, and the ids that block it.
