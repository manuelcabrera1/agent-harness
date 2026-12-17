---
name: build
description: Take a ticket or a concrete change all the way to an open PR and babysit it until CI is green - approved tests, TDD without committing, review-loop, single-purpose commits, PR, tracker, babysit. Use when the user asks to implement a ticket end to end ("/build ABC-123", "implementa este ticket", "llévalo hasta la PR"), or when /dev or /diagnose hand over a change.
---

# build

From a ticket or a prompt to an open PR with green CI. The user stops you at two **checkpoints**; everything between them runs on its own. Reply to the user in the language they wrote in.

The **config** comes from its resolver: `python3 <harness>/scripts/harness_config.py <file>`, run from the checkout (`<harness>` is two levels above this skill's real directory: `realpath` the base directory, then `../..`), prints the path of `<file>` for this project. When it fails, stop and relay its message. Read its `tracker.md` for tickets, `workflow.md` for ids, branches and version control. **Repo conventions** rank above that config: `harness_config.py --conventions` reports them, and [`<harness>/docs/repo-conventions.md`](../../docs/repo-conventions.md) says how to use them and when a doubt stops you.

## 1. Intent

- **With a ticket**: **read** it. Its solution, acceptance criteria and out of scope (when present) are the intent.
- **An epic** (the **read** lists sub-issues): tell the user that #<n> is an epic, which `build-stack` delivers as one PR per sub-issue, and invoke `build-stack` with its id. The hand-over ends `build`: the ticket stays as it was.
- **Without one**: write a **mini-spec** from the prompt or the diagnosis that handed over: intent in 1-2 sentences, numbered acceptance criteria, out of scope.

When the repo has a `contributing` convention, read it now: its rules bind the tests, the code and the commits of this change.

Explore the code the change touches until you can name the **seams**: the public interfaces the tests will drive. Prefer existing seams and the highest one available.

## 2. Checkpoint 1: acceptance criteria and tests

The user reads this message to check, in one pass, that each acceptance criterion has the tests that prove it. Lay it out so every criterion sits right above its tests, and write nothing else:

```
- **AC1** A valid code lowers the total
  1. `orders/create-order.e2e.test.ts`
     Given a 100 € cart and a 10 % code
     When the order is created
     Then the total is 90 €
  2. `orders/create-order.e2e.test.ts`
     Given a 15 € cart and a fixed 20 € code
     When the order is created
     Then the total is 0 €
- **AC2** Email on applying the discount
  ⚠️ no test

**Out of scope:** stacking codes, the admin panel.
**Decisions:** the discount reaches the response as `Money`, not a bare number · tests seed through `anOrder().withDiscount()`, not raw rows.
```

- **Criteria**: the ticket's wording, numbered as in the ticket. A criterion without a test shows ⚠️; a test that covers no criterion does not belong in the list. Each criterion is a bullet and its tests a list nested under it, indented to the bullet's text: that nesting is what renders the tests under their criterion.
- **Tests**: numbered across the whole list. The test file goes on the first line, and it is the seam the test drives. Given, when and then go on one short line each: the concrete situation and result, no prose. Coming from /diagnose, test 1 is the reproducing test, already written and red: mark it 🔴.
- **Decisions**: those already taken that the tests do not show, such as how a value object reaches a response, the shape of a contract field, how the tests seed their data. One short clause each, with the alternative discarded. They go here, where the user approves them with the tests, even when an insight block also mentions them.

Ask the user to approve, remove (by number) or add. Without a ticket, this checkpoint also approves the ticket's content.

Done when the user approves a list.

## 3. Ticket

- Without a ticket: invoke `create-ticket` with the approved mini-spec and tests; it **starts now**.
- With a ticket: **start** it unless it is already in progress.

Keep the ticket id: the branch and the PR carry it.

## 4. Implement

Invoke `tdd` and follow its loop, with these changes:

- The seams and tests approved at checkpoint 1 are the pre-agreed seams: no further confirmation.
- One approved test per cycle, red then green.
- **Leave everything uncommitted.** `commit-split` writes the history at the end.
- **Convention over precedent.** Before writing a seed, a mapping or a projection, check the conventions for that area: the repo's `AGENTS.md` and docs, and the memory entries whose description matches it. When the code nearby does it another way, the convention wins: the precedent may belong to another layer. When a test helper drops data the test needs, extend the helper.

  Example: an end-to-end test needs an order with a discount. The test builder has `withDiscount`, but the helper that saves orders for tests does not persist the discount.
  - Wrong: drop `withDiscount` and write the discount straight into the database from the test, copying a repository test that seeds raw rows.
  - Right: keep `anOrder().withDiscount(10).build()` in the Arrange and make the saving helper persist the discount, so every test seeds through the builder.

Run typecheck and the single test file as you go. A test that proves unnecessary, or a missing one, changes the list: note it for the final report rather than asking.

## 5. Polish

Invoke `polish`, passing the intent and the out of scope from step 1. Keep its proposals for checkpoint 2.

## 6. Review

Invoke `review-loop`, passing the intent, the acceptance criteria and the out of scope from step 1.

## 7. Checkpoint 2: decisions

Only when `review-loop` returns items under **Needs decision** or `polish` left proposals: show them, one line each with the options and its recommendation, and wait. Apply the answers. With nothing to decide, go straight on.

## 8. Verify

The only check run of the flow besides the TDD cycles of step 4: `polish` and `review-loop` run none. From here on the tree changes only through the linters of `commit-split`, so what passes is what gets committed.

Run the full tests, lint and typecheck of every workspace the change touches. Fix a failure the change caused in place when the fix keeps every exported name, signature, type and the intended behaviour, in at most ~10 lines; a bigger fix goes back to step 6. Done when they pass, or when a failure is shown to predate the change.

## 9. Publish

1. Invoke `commit-split`, on the branch named after the ticket.
2. Push the branch as `workflow.md` says, then invoke `create-pr` with the ticket id, asking for an unattended PR. Invoking `/build` is the user's request to push and open that PR, ready for review.
3. Invoke `tracker-sync`.

## 10. Report

- The PR as a link, and the ticket as a link named by its title.
- The commits, oldest first.
- Tests that changed against checkpoint 1: added, removed, and why.
- The review's follow-ups.

## 11. Babysit

Invoke `babysit-pr` with the PR, right after the report. The build is done when the required checks are green on the PR's head; tell the user then. `babysit-pr` keeps watching the teammates' review after that.

## Stack mode

`build-stack` starts each slice of an epic with `/build #<ticket> in stack mode`, naming its position `<k>/<total>`, its base branch, the next ticket and a **status file**. Every step runs as written, with these changes:

- **Checkpoints.** The user answers checkpoints 1 and 2 in this pane, as in any build.
- **Branch.** `commit-split`'s branch stacks on the base: `but branch new <branch> --above <base>`, or a plain new branch when the base is the default branch.
- **PR.** Ask `create-pr` for an unattended **intermediate PR** with the epic, the base, the position and the next ticket.
- **Evidence slice.** The slice at the top, whose next ticket is `none`, proves the whole feature. Its tests are end to end. `review-loop` reviews the whole stack: pass it the default branch as its base and every slice's branch in the ledger, with this session's work, and as its intent the epic plus every slice's acceptance criteria and out of scope, read from the tracker, in place of step 1's. Ask `create-pr` for an unattended **evidence PR** instead of an intermediate one.
- **Babysit.** Invoke `babysit-pr` with the epic and this ticket, so each fix waits for the stack's write turn.
- **Status file.** It is how the orchestrator follows you: `key: value` lines it reads on its own. After the PR opens, write `branch: <branch>`, `pr: <url>` and `state: pr-open`; each time `babysit-pr` sees the checks green, set `state: ci-green`. When a checkpoint's discussion changes the scope of a ticket higher in the stack, add `drift: #<n> <what changes>`, one line per ticket, and keep building your own slice: the orchestrator holds that slice and proposes the edit. When you cannot go on without someone outside this pane, write `blocked: <why>`: the user reads that reason in a notification. Delete that line once you go on.
