---
name: dev
description: Entry point. Read the prompt, pick the flow (design, diagnose, build, build-stack, explore) and run it.
disable-model-invocation: true
---

# dev

Pick the flow from the prompt, announce it in one line, and invoke it with the prompt as its input. Reply in the language the user wrote in.

The **config** comes from its resolver: `python3 <harness>/scripts/harness_config.py <file>`, run from the checkout (`<harness>` is two levels above this skill's real directory: `realpath` the base directory, then `../..`), prints the path of `<file>` for this project. Resolve `workflow.md` to match a ticket id, and `tracker.md` to **read** the ticket an id names. When `workflow.md` fails, route without the id pattern; when the **read** fails, route the id to `build`.

| Signal in the prompt | Flow |
|---|---|
| A ticket id whose **read** lists sub-issues (an **epic**), or an epic to implement whole: «implementa la épica», «in a stack» | `build-stack` |
| A ticket id (the pattern in the config's `workflow.md`) without sub-issues, or a concrete change to make: «implementa», «añade», «haz que…» | `build` |
| Something broken: «por qué falla», «está roto», an error, a stack trace, a failing test | `diagnose` |
| An initiative or a plan to shape: «nos llega una iniciativa», «se quiere plantear», «producto pide» | `design` |
| A question to answer: «investiga cómo funciona», «dónde se…», «qué opinas de» | `explore` |

Announce, in the user's language: `→ <flow>: <why, in a few words>. Not that? Tell me.` (for an epic: `→ build-stack: #<n> is an epic with <k> sub-issues. Not that? Tell me.`) and invoke it straight away; the user corrects you by answering.

When two flows fit equally, ask once with `AskUserQuestion`, the likelier flow first. A ticket id wins over everything else: an epic goes to `build-stack`, and any other ticket to `build`, even one that turns out to be a bug report, since `build`'s checkpoint shows what it understood.
