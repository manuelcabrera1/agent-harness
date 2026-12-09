# Visual evidence

Adapted from CodelyTV's `create-pull-request` skill (MIT): https://github.com/CodelyTV/agent-harness/tree/main/.agents/skills/create-pull-request

Screenshots of a change a user can see, and a video only when the user asks for one.

## What to capture

- The main change, not a side effect of it. For a fix, the Before with the failure matters most: capture it even when the page looks the same, in the form that shows it (the error state, the console error, the failed response).
- Both sides with the same input: same route, same data, same viewport and crop.
- Only the widths and variants the change affects. A desktop-only screen gets desktop; add mobile, dark mode or another language only when the change reaches them, and say in one line why a side is missing.
- A defect of a few pixels gets a close-up crop, the same on both sides.

## How to capture

1. `mkdir -p "$TMPDIR/pr-evidence"`. Never commit the captures.
2. Before: the base branch running locally or its preview deployment. After: the branch. Drive both with a browser automation tool (Playwright) at the same viewport.
3. If the Before cannot run without real effort (a seeded database, a service you cannot start), ask the user instead of skipping it silently: they may have a screenshot, or accept After only.

## In the body

One line saying where each side comes from, then a table per thing to prove:

```markdown
Before is `master` at `a3d91f2` and after is this branch, both on the local server at `/deals` with the same seed data.

| Before | After |
| ------ | ----- |
| ![Deal list before](/abs/path/pr-evidence/before.png) | ![Deal list after](/abs/path/pr-evidence/after.png) |
```

## Attach

`gh pr create` and `gh pr edit` take `--attach <file>` (gh 2.99 or later, GitHub.com only), once per file, up to 50:

- A file the body references by the same absolute path is uploaded and the reference rewritten to its URL. Run `gh` from the repo root.
- An attached file the body does not reference is appended at the end of the body.
- If some uploads fail, the PR is still created and gh exits non-zero: rerun `gh pr edit --body-file … --attach …` with the missing files.
- Afterwards, open the PR and check that no local path is left in the body.

## Video, only when asked

- Under 60 s and under 10 MB; split a longer flow.
- Keep the action and its result in frame (a toast, a side panel), with a visible cursor and a pause of about 1 s after each action.
- One sentence above it with the steps it shows. gh appends a video at the end of the body: move its URL under that sentence with `gh pr edit`.
