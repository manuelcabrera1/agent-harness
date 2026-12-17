---
name: create-pr
description: Create a GitHub pull request with a descriptive title derived from the branch's commits and a body composed from a configurable core template plus a fragment for the kind of change (feat, fix, refactor, perf, chore), linking the ticket in whichever issue tracker the user configured (ClickUp, Jira, Linear, GitHub Issues, or none), and publishing a review guide as a pull request artifact when the PR is too large for its body. Use this skill whenever the user asks to "create a PR", "open a pull request", "abrir PR", "crear pull request", or invokes /create-pr — even if they don't specify the format explicitly. The skill reads its conventions from a preferences file and runs a short setup interview the first time, so also use it when the user wants to configure or change them: "set up create-pr", "change my PR template", "cambiar la plantilla de PR", "que no haga push".
---

# Create Pull Request

Create a GitHub pull request with `gh`: a title derived from the branch's commits and diff, and a body built from the configured template.

No team's workflow is baked in here. The tracker, the template, the voice and the habits all come from the preferences in the project config and from the repo's own PR template — [preferences.md](preferences.md) has where they live, the resolution order, the setup interview and the full schema. This file is the craft: how to read the branch, what makes a good title, and what makes a body worth a reviewer's time.

## When to use

When the user asks to create or open a PR — `/create-pr ABC-123`, `crea una PR para ABC-123`, or a bare "create a PR". Also when they ask to set up or change any of the conventions, in which case run the interview and stop there.

This skill creates the PR and nothing else. It never commits, amends or force-pushes, whatever the preferences say.

### Unattended

When the invocation asks for an unattended PR, open it **ready for review** and skip the confirmation of step 8, whatever the preferences say: the caller's own checkpoints already approved the change, and CI only runs the full pipeline on an open PR. The caller pushes the branch first. Every other step runs as written, evidence and review guide included: capture everything the repo lets you capture on your own, such as a command's output on each side, and leave out only what needs the user (a seeded database, a login, a recording), naming it in the report.

### Intermediate PR in a stack

When the invocation asks for an **intermediate PR**, it names the slice's position `<k>/<total>` in a stack, its epic, its base branch and the next ticket. The PR is one layer of a stack: it proves it breaks nothing, and the evidence PR at the top of the stack proves the whole feature.

- Pass `--base <base>` to `gh pr create`.
- The body opens with a `## Stack` section, above Problem: `Slice <k>/<total> of #<epic> · base \`<base>\` · next #<next>`.
- How I verified it lists the tests run with their results and the CI checks the PR must pass. Step 6 gives no evidence: no screenshots, no Before and After.

### Evidence PR in a stack

When the invocation asks for an **evidence PR**, it names the same as for an intermediate PR, with no next ticket: the PR sits at the top of the stack and proves the whole feature.

- Pass `--base <base>` and open the body with the `## Stack` section, ending with `top of the stack` instead of the next ticket.
- How I verified it lists the end-to-end tests of the whole feature with their results, and the CI checks.
- Step 6 decides the evidence for the whole stack's diff against the default branch, not only this branch's: the reviewer judges the feature here.

## Workflow

### 1. Load configuration

Before anything else, read the project's preferences and the template they resolve to, as [preferences.md](preferences.md) says. If the project config holds no preferences file, run the setup interview from it, write the file, then continue with the PR the user asked for. If a file exists but is malformed or partial, fill the gaps with schema defaults, say which ones you defaulted, and carry on.

Then read the repo's `contributing` and `pr-template` conventions when it has them: run `python3 <harness>/scripts/harness_config.py --conventions` from the checkout (`<harness>` is two levels above this skill's real directory) and handle what it reports as [`<harness>/docs/repo-conventions.md`](../../docs/repo-conventions.md) says. What it asks of a PR (title, sections, checklist, base branch) ranks above the preferences, and so does the repo's PR template, which is the core of the body.

Everything below reads settings by name — `tracker.required`, `push`, `detail` — and those names are defined in the schema.

### 2. Gather context

In parallel:

- `git status` — clean tree and branch name
- `git rev-parse --abbrev-ref HEAD` — current branch
- `git symbolic-ref refs/remotes/origin/HEAD` (or `git remote show origin | grep "HEAD branch"`) — the base branch, unless `base_branch` pins one
- `git log <base>..HEAD --pretty=format:"%h %s"` — the commits
- `git diff <base>...HEAD --stat` — the size
- `git diff <base>...HEAD` — the actual changes, so the Solution reflects what happened rather than what the commit subjects claim

If the branch has no upstream (`git rev-parse --abbrev-ref --symbolic-full-name @{u}` fails), follow `push`: stop and ask the user to push, offer to push, or push with `git push -u origin HEAD` and say so.

### 3. Resolve the ticket

Skip this entirely when `tracker.name` is `none`.

Otherwise take the id from the user's invocation, or look for one in the branch name using `tracker.id_pattern` — `feature/ABC-123-retry-webhooks` gives you `ABC-123`. A detected id is a suggestion, so confirm it rather than assuming. With no id and `tracker.required` true, ask before doing anything else and never invent one; with `required` false, drop the ticket line from the body and move on.

The URL comes from `tracker.url_template` with `{id}` substituted. With `tracker.name: github` the ticket line is `Closes #<id>`, so merging the PR closes the issue.

### 4. Compose the title

The title says what the PR achieves, in the words a teammate would use to tell someone else about it: short, plain, under `title.max_length`, and written in `title.language`. Describe the outcome rather than the mechanism, so `fix(auth): reject password reset tokens after first use` beats `fix(auth): add used flag check to ResetPassword`. Avoid filler verbs like "improve", "update", "handle" or "refactor some" unless they really are the change, and skip any lead-in like "this PR" or "changes to". If the reader still has to open the PR to learn what it does, rewrite the title.

Derive it from the commits and the diff — not from the ticket id, and not by copying one commit subject verbatim unless that subject already summarises the whole PR.

With `title.convention` set to `auto`, look at recent commits on the base branch and follow what you find; under conventional commits that means `type(scope): short description`, present tense, lowercase after the colon, no trailing period. Pick the scope the same way, from the surrounding history, or from `title.scope` when it says how scopes work here. Keep the ticket id out unless `title.include_ticket_id` is on.

### 5. Compose the body

The body is the core template plus the fragment for this kind of change, in that order. Decide the kind first, per `change_type`: normally the conventional-commit type of the title you just wrote (`feat`, `fix`, `refactor`, `perf`, `chore`), or the same vocabulary inferred from the diff when the repo doesn't use conventional commits. What the user says outright — "this is a refactor" — wins over both. One kind per PR: pick what dominates the diff instead of stacking fragments, so a feature that also carries a migration is a `feat` whose deploy order goes in the core's rollout section. [preferences.md](preferences.md) has the lookup order and how to add or override a fragment.

Then fill it in. Angle-bracket text is an instruction to you: replace it, and never leave one in a PR body. Substitute `{{TICKET_URL}}` and `{{TICKET_ID}}`, dropping the whole line when there's no ticket. Strip HTML comments; keep any checkbox list and tick what genuinely applies. Translate the headings into `language` along with the prose you write under them, so a Spanish body carries `## Solución` rather than a Spanish paragraph sitting under `## Solution`.

**A section you can't fill honestly gets deleted, heading included.** Never leave a heading with nothing under it, never write "N/A" or "nothing", and never invent content to fill one — a section like that costs the reviewer a read and returns nothing. On a small PR most fragment sections legitimately disappear and the body collapses back to Problem, Solution, Review and How I verified it; that's the template working as intended, not a gap you need to cover. Review and How I verified it go on every PR; step 6 decides the evidence on its own, whatever the size of the PR.

Problem and Solution are where the writing happens, whatever fragment follows them. Both go straight to the point: open with the fact itself, not with "This PR…", "In order to…" or "The goal of this change is…", don't repeat what the title already said, and cut any sentence the reviewer wouldn't miss. When a sentence is about a specific place in the code, name the file (`src/auth/ResetPassword.ts`) or symbol in backticks instead of describing it at length; a precise reference is shorter than a paraphrase and lets the reviewer jump straight there.

**Problem** is a plain statement of the issue or need being addressed, one or two sentences. Don't smuggle the solution in here.

**Solution** describes what changed and, above all, *why*. The diff already shows the *what*; what saves the reviewer time is the reasoning the diff can't show. With `detail: proportional` — the default — scale it to the PR, leaning on the commits as a guide but writing a coherent summary rather than a commit-list dump:

- **Small, self-explanatory PR** (a fix or a tweak, one or two commits, small diff): one or two sentences, straight to the point. If the title and diff already make the intent obvious, don't restate them at length. Padding a small PR buries the signal.
- **Medium PR**: a short list of the meaningful changes, each with a clause of rationale where it isn't obvious.
- **Large PR (~500+ lines), especially features and refactors**: walk through each meaningful change and justify it. For a refactor, say what moved and why the new shape is better; for a feature, cover the main pieces and the decisions behind them — trade-offs weighed, alternatives rejected, follow-ups left. Treat this as required: at this size the reviewer can't reconstruct the intent from the diff, and a bare change list forces them to reverse-engineer your reasoning. The justification *is* the deliverable. When step 7 writes a review guide, the walkthrough moves there and the Solution keeps the key decisions in a few lines.

Length is proportional both ways. A one-line fix gets a one-line solution; a 500-line refactor gets a real walkthrough, but even there each point is a sentence or two of substance, not a paragraph of context. `detail: minimal` collapses this to a couple of sentences regardless of size, and `thorough` walks through the changes even on small PRs.

**Review** tells whoever opens the PR, before they read a line of diff, how much attention it asks for. Both lines are on every PR, the smallest included.

- **Complexity** is how hard the change is to review, not a verdict on its quality: `low` for a change the reviewer can hold in their head at once, `medium` for one that needs the reviewer to follow it across several files, `high` for one that spreads across modules, changes a contract or carries decisions they must weigh. Name what makes it so, `medium · a new endpoint, use case and table`. When the repo has a `REVIEW.md` that defines the levels, use its definitions and name the criterion that applies.
- **Merge risk** is a traffic light for how much of production breaks if the change is wrong. 🟢 `low`: nothing a user sees, or a failure that stays in one place and shows at once (docs, tests, tooling, a leaf feature, code behind a disabled flag). 🟡 `medium`: one feature or some of the users degrade, and reverting the PR fixes it. 🔴 `high`: a core flow can go down (payments, auth, sign-up, a contract other services read), data can be lost or corrupted, or reverting does not undo it (a migration, a backfill, an email already sent). Name the concrete thing that would break, `🟡 medium · a wrong total would show on every cart until reverted`. Rate by what the diff touches, not by how confident you are in it: well-tested code on the payment path is still 🔴.

**How I verified it** lists the commands you ran, each with its real result (`npm test` → 42 passed), then what you did not check and why. Never write a check you did not run: a reviewer reads this section to decide what they still have to try themselves. When this session ran nothing, run the branch's tests now, or say in one line that nothing was run, rather than dropping the section.

**Alert blocks are the exception, not part of the template.** The default body carries no alerts at all, and that's the right outcome for most PRs, large ones included. The prose already tells the normal story; an alert is a flare that hijacks attention, so it only pays off when missing it would cause harm. With `alerts: sparing`, apply this test before adding one: *if the reviewer skipped this line, would something real go wrong?* If not, the point belongs in the Solution prose or nowhere. When one earns its place, match the type to the stakes — `> [!WARNING]` / `> [!CAUTION]` for something that can break, regress or bite later (breaking change, risky migration, data-loss risk); `> [!IMPORTANT]` for a constraint the reviewer must understand to work with the change correctly. `> [!NOTE]` and `> [!TIP]` are almost always decoration; write those as prose.

Write the body in `language`, regardless of the language of the conversation, the commits or the ticket — translate the source material instead of mirroring it. Follow `tone` for wording, and `extra_instructions` for anything the schema doesn't cover. Add the attribution footer only if `attribution_footer` is on, and a test-plan section only if the template has one or the user asks.

### 6. Decide the evidence

Evidence lets the reviewer see the change without running it. Every PR whose change can be observed outside the tests carries it, however small the diff; leave it out only when the first row applies. Pick the kind from each row that matches.

For a fix, the Before with the failure is the most important part. Capture it even when the Problem already names the wrong value: a sentence says the bug existed, the captured output proves it.

| The diff shows | Evidence | Read first |
|---|---|---|
| Nothing observable outside the tests: config, CI, docs, tests, a chore, a refactor inside one component | None | — |
| A behaviour change without UI: an endpoint, a use case's result, a command, a job | The same input on each side and each side's output (request and response, command and output) in code blocks, trimmed to the relevant fields | — |
| A change in how components call each other: who calls whom, the order of calls, a routing decision, module dependencies | A Before/After diagram pair, on top of any other evidence | [references/architecture-diagrams.md](references/architecture-diagrams.md) |
| Something a user can see: a screen, a component, an email, a copy | Before/After screenshots | [references/visual-evidence.md](references/visual-evidence.md) |
| A flow the user asks to see recorded | A short video | [references/visual-evidence.md](references/visual-evidence.md) |

Read a reference only when its row applies, never up front. Never record a video unless the user asks for one.

The evidence goes where the fragment already asks for it — `Shape before and after` for a refactor's diagrams, `Screenshots` for a feature, `Reproduction` for a fix's Before. When the fragment has no place for it, give it a section of its own, `## Evidence` (translated), after the fragment.

### 7. Decide the review guide

Some PRs are too large for the body to hand over their context. For those, write a **review guide**, a walkthrough with a reading order, a diagram of the change's shape and the decisions behind it, and publish it as a pull request artifact. The body stays the summary and links to it. Follow `review_guide`. With `auto`, the default, write one when either holds:

- the diff is large, about 500 changed lines or more, generated files and lockfiles aside;
- the change spreads across several modules or layers, so a reviewer would have to rebuild the order to read it in.

Otherwise no guide: on a small or medium PR the body already carries the context, and a second document is one more thing to read. `always` writes one for every PR that is not docs, config or tests only; `never` turns the step off.

When a guide applies, read [references/review-guide.md](references/review-guide.md) and write it. The body does not mention it yet: step 10 adds the link once the guide is published. Keep the Solution to the key decisions in a few lines: the walkthrough lives in the guide.

### 8. Show the draft and confirm

With `confirm_before_create` on, show the proposed title and body, and the review guide when there is one, and wait for confirmation or edits. A PR is visible to the team the moment it exists and can't be quietly unsent, so don't skip this because the user asked for autonomy earlier in the session.

### 9. Create the PR

Use a HEREDOC so the body renders correctly:

```bash
gh pr create --title "the title" --body "$(cat <<'EOF'
## Problem

...

## Solution

...
EOF
)"
```

Add `--base <branch>` when the detected base isn't right, `--assignee <assignee>` unless it's `none`, `--draft` per `draft`, `--reviewer` / `--label` for each configured entry, and one `--attach` per screenshot or video the body references. Return the PR URL when it's created.

### 10. Publish the review guide

When step 7 wrote a guide, publish it as [references/review-guide.md](references/review-guide.md) says. Once `publish` succeeds, read the PR's current body with `gh pr view <pr> --json body -q .body`, add one line at the top of the Solution, `📖 Review guide: <artifact URL>` (translated), and write it back with `gh pr edit <pr> --body-file -`. When it can't be published, leave the body as it is, tell the user why and how to enable it, and give them the guide's text so they can decide whether to post it.

## Examples

Both use the shipped core and fragments, on a repo that follows conventional commits.

### Small PR (single fix)

Commits: `fix(auth): mark reset token as used in ResetPassword`

Title: `fix(auth): reject password reset tokens after first use`

The `fix` fragment brings Root cause, Regression guard and Reproduction. The root cause is what the diff can't show, the test is worth naming, and a reused token can be observed from outside, so the Reproduction carries the Before and the After. Only the core's rollout section goes:

```markdown
## Problem

Resolves https://tracker.example.com/t/ABC-123

`ResetPassword` accepted the same reset token more than once, so a link that leaked from an inbox stayed usable after the password had already been changed.

## Solution

`ResetPassword` (`src/auth/ResetPassword.ts`) now consumes the token in the same transaction as the password update and fails when it has already been used.

## Review

- **Complexity:** low · one use case and its test
- **Merge risk:** 🔴 high · a wrong check would block every password reset until reverted

## How I verified it

- `npm test -- ResetPassword` → 6 passed, the new one included.
- Not checked: the reset email itself; the change does not touch it.

## Root cause

The token was only checked for expiry, and nothing marked it spent — a second request inside the validity window looked identical to the first.

## Regression guard

`ResetPasswordTest::rejects_a_token_that_was_already_used` fails without this change.

## Reproduction

**Before** — the second request still resets the password:

    POST /password-reset {"token": "t_81f", "password": "…"}
    200 OK

**After** — the second request is rejected:

    POST /password-reset {"token": "t_81f", "password": "…"}
    410 Gone {"error": "token_already_used"}
```

### Larger PR (several commits and an architectural decision)

Size alone doesn't call for an alert block. The examples show only the sections that carry the point; a real body also has Review and How I verified it.

Title: `feat(notifications): send all transactional email through one swappable sender`

```markdown
## Problem

Resolves https://tracker.example.com/t/ABC-456

Each use case that sends email built its own payload and called the provider SDK directly, so the same retry and templating logic was duplicated three times and the domain could not be tested without network access.

## Solution

- Introduce an `EmailSender` port in the notifications domain with a provider-backed adapter in infrastructure, so the domain depends on the port instead of the SDK.
- Route the sign-up, reset-password and invitation flows through the port, dropping the retry logic duplicated across all three.
- Move the inline SDK calls behind the adapter and update the container wiring, which leaves the domain free of provider imports and lets the tests use an in-memory sender.

## What it does now

Nothing changes for the user: the three flows send the same emails they sent before, now through a single sender that can be swapped per environment.

## Out of scope

Marketing email still goes through the old path — ABC-461 moves it once this lands.
```

### When an alert actually earns its place

Only when skipping it would cause real trouble — here, a breaking change reviewers must act on before merging:

```markdown
## Solution

Rename the `owner_id` column on `documents` to `account_id` and update all readers.

> [!WARNING]
> Requires the `2026_06_rename_owner_id` migration to run before deploy. Deploying the code without the migration breaks the document list endpoint.
```

## What not to do

- Don't invent a ticket id. If you don't have one and the tracker requires it, ask.
- Don't push, force-push, commit or amend beyond what `push` allows.
- Don't hardcode a tracker URL, a ticket prefix, a template heading or a scope convention into this skill. Those belong in the preferences, which is the whole point of them.
- Don't pad a small PR — and don't under-document a large one. A 500+-line feature or refactor that lists changes without justifying them, in the Solution or in its review guide, is incomplete.
- Don't dump raw `git log` output as the Solution. Summarise.
- Don't write a title that describes the mechanism or hides behind a vague verb; say what the PR achieves.
- Don't open Problem or Solution with a preamble or restate the title in them. Lead with the fact.
- Don't reach for an alert block by reflex; size or "architectural-ness" doesn't justify one, a concrete gotcha does.
- Don't leave `<angle bracket>` instructions or unresolved `{{PLACEHOLDERS}}` in the body.
- Don't keep a section you have nothing to put in, and don't fill it with "N/A" or invented content. Delete it, heading included.
- Don't leave evidence out because the PR is small or because the prose already names the values; and don't add the wrong kind. Screenshots of a backend change, a diagram of a refactor that moved nothing between components, or a video nobody asked for cost the reviewer a read and prove nothing.
- Don't stack fragments for two or three kinds of change. One PR, one kind, whatever the diff also happens to touch.
- Don't write in the conversation's language when `language` says otherwise.
- Don't publish a review guide for a PR the body already explains, and don't copy the guide's walkthrough into the body.
- Don't rate the merge risk by how confident you are in the change; rate it by what in production it touches.
