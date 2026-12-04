---
name: polish
description: Polish a green, uncommitted change before its review - delete the comments the code can carry and simplify (KISS, YAGNI) without changing behaviour.
---

# polish

The step between a green implementation and its review. You reread the change as its first reader would and make it read like a book: names and structure carry the meaning, comments survive only as warnings, and nothing is left that the intent does not need. **Behaviour stays the same**: every test that was green stays green, with its assertions untouched.

Polish is about quality, not correctness: bugs and missing criteria are `review-loop`'s job. Reply to the user in the language they wrote in.

## 1. Scope and standards

Pin the change with one diff command, reused at every step: this session's uncommitted change, as the harness config's `workflow.md` says (the `.config/` directory two levels above this skill's real directory), untracked files included.

Every edit stays on lines the change already touches. Code around it keeps its comments and its shape, even where it breaks the rules below.

Read the standards that govern the change: the repo's `AGENTS.md` / `CLAUDE.md` along the touched paths, the user's instructions in context, and the memory entries whose description matches the area. Where they disagree with this skill, they win.

Record the size baseline: the diff command with `--shortstat`, plus the line count of untracked files in scope.

## 2. Simplify

Walk every changed function, type and test with these questions, in order. Each "no" is an edit.

1. **YAGNI**: does the intent need it? Parameters, options, branches, guards, generic types, interfaces with one implementation, config and exports with no caller exist only when something in the change uses them.
2. **KISS**: is this the plainest shape? One layer of indirection less, a single-use helper inlined when its name adds nothing, early returns instead of nesting, the standard library or an existing helper of the codebase instead of a hand-rolled one.
3. **Names**: does each name say what the thing is, in the domain's vocabulary? Functions read as verbs, booleans as questions.
4. **Duplication**: is each meaning written once? Merge real duplicates inside the change; two lookalikes that change for different reasons stay apart.
5. **Dead code**: unused imports, variables, branches, commented-out code and debug logs go.
6. **Tests**: each test's setup carries only the data its assertion depends on, through the fixtures and builders the module already uses.

Apply an edit in place when it keeps the behaviour and every exported name, signature and type that code outside the change uses. Anything else becomes a **proposal**: an edit that changes behaviour or a contract, reaches beyond the change, or needs a test's assertion to move. Prefer deleting to adding: a polish that grows the diff needs a reason.

## 3. Comments

Last, with the code already in its final shape, walk every comment the change adds or edits: line comments, JSDoc, TODOs and the ones in tests. A comment the change only moved, word for word, is not new and stays as it was.

Each new comment is deleted by default. First make the code say it (a name, an extracted function or constant, an early return), then delete it; the business context and the why of the change go to the commit message or the PR body. A comment survives only when the standards of step 1 call for it; where they say nothing about comments, only a warning the code cannot carry survives: a deliberate omission or divergence someone could "fix", a workaround and its cause, or a link to an external spec. Survival is decided whole: a comment either stays as the shortest sentence that carries its warning or is deleted, never shortened instead of deleted.

Done when every new comment is gone or names the standard or warning that keeps it.

## 4. Verify

Run typecheck, lint and the tests covering the change. An edit that breaks a check is reverted and becomes a proposal. Measure the size again.

Done when the checks pass and the size is at or below the baseline, or the growth has a stated reason. Leave the edits uncommitted: the caller writes the history.

## 5. Report

In the user's language, at a glance:

- First line: size before → after and the check results.
- **Applied**: comments deleted and kept (counts), each kept one with the standard or warning that keeps it, then one line per simplification: `` `file:line` `` and what changed.
- **Proposals**: numbered, one line each: `` `file:line` ``, the edit, and what it would change (signature, behaviour, scope).

Return the report to the caller: it decides when the proposals reach the user.
