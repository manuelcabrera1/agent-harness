# Handoff file

The file `build` writes for a subagent with everything a step needs that the subagent cannot read elsewhere. The subagent reads the ticket, the code and `workflow.md` on its own; the handoff carries what lives only in the orchestrator's conversation. Write it as `<ticket id>-handoff.md`, without a leading `#`, in the session's scratchpad, from the template below, and fill every section: one with nothing to say holds `none`.

```markdown
# Handoff <ticket id>: <ticket title>

## Ticket

<the ticket id as the tracker writes it, and its URL; for a build without a ticket, the one create-ticket made>

## Intent

<1-2 sentences: the ticket's solution, or the approved mini-spec's intent>

## Acceptance criteria

1. <each criterion as approved at checkpoint 1, numbered as in the ticket>

## Out of scope

- <each item from the ticket or the mini-spec>

## Decisions

- <each decision approved at checkpoints 1 and 2: the choice, and the alternative discarded>

## Tests changed against checkpoint 1

- <added|removed> `<file>` <given/when/then in one line>: <why>

## Review follow-ups

- <each item review-loop left as a follow-up>

## Session changes

- `<path>`: <whole file | the hunk or hunks this session wrote, named by what they change>

## Stack

<only in stack mode; otherwise the section holds `none`>
- Epic: <epic id>
- Position: <k>/<total>
- Base: <base branch>
- Next: <next ticket id> | none
```

**Session changes** is the ownership boundary: the subagent commits what it lists, plus its own verify fixes, and nothing else. Name each file as `workflow.md`'s Session scope lists it, and a hunk by its content rather than by id, since ids change between runs.
