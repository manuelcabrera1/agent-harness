# Review guide

A review guide hands a large PR's context to whoever opens it: the assigned reviewer, and anyone who lands on the PR later to learn what it did. It is a Markdown document published as a [pull request artifact](https://docs.github.com/en/pull-requests/how-tos/review-pull-requests/adding-artifacts-to-a-pull-request), so it sits in the PR's **Artifacts** tab, pinned to the commit it describes, instead of growing the body.

The body stays the summary. The guide is the walkthrough the reviewer follows with the diff open beside it.

## What goes in it

Write it in `language`, like the body. Each section is short; delete the ones with nothing to say, as in the body.

1. **In one paragraph**: what the PR does and why, for someone who has not read the ticket.
2. **The shape**: a Mermaid diagram of the components the PR adds or changes and how they call each other, about 12 nodes at most. Mark what is new in green and what changes in amber, as in [architecture-diagrams.md](architecture-diagrams.md). One diagram is enough; draw a Before only when the PR rewires something that already existed.
3. **Reading order**: the files or commits in the order that makes the change easiest to follow, each with one line on what to look at there. Put the core of the change first and the bulk last: a 300-line data table or a generated file goes at the end, marked as skimmable, with what to check in it.
4. **Decisions**: each decision a reviewer must weigh, with the alternative discarded and why. These are the reasoning the diff cannot show, such as a cap, a default, a matching rule or a boundary chosen on purpose.
5. **Where to focus**: the few hunks where a mistake would hurt most, tied to the merge risk in the body.
6. **Out of scope**: what a reviewer might expect and will not find, with the follow-up tickets.

Link files and lines with the PR's diff URLs or plain paths in backticks; never paste large chunks of code, the diff is one tab away.

## Publish it

Write the guide to a temporary file outside the repository, `"${TMPDIR:-/tmp}/review-guide.md"`, and publish it after the PR exists:

```bash
gh pr-artifact publish <pr-url> --name "Review guide" --body-file "${TMPDIR:-/tmp}/review-guide.md"
```

- The artifact is pinned to the PR's head commit. Publishing again under the same name replaces it with a new version.
- When `gh pr-artifact` is not installed, install it with `gh extension install github/gh-pr-artifact` and retry.
- Pull request artifacts are in public preview and enabled per user (profile → **Feature preview** → **Pull Request Artifacts**). When publishing fails for lack of access, keep the PR as it is and tell the user how to enable the preview; the guide's text stays in the report so nothing is lost.

The artifact's URL, `https://github.com/<owner>/<repo>/pull/<n>/artifacts/<id>`, comes from the output of `publish` or from `gh pr-artifact list <pr>`.
