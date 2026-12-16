---
name: tracker-sync
description: Reconcile the issue tracker with what a session actually decided, so course corrections land in the ticket. Use as the last step of /build, after the PR is open, or when the user asks whether the tracker is aligned ("is the tracker up to date?", "sync the tracker", "¿está el tracker alineado?", "sincroniza el tracker").
---

# tracker-sync

The tracker is the source of truth; the transcript is not. Over a session the user redirects: an approach gets rejected, scope is dropped, a rule is sharpened, a follow-up is deferred. Each redirection that never reaches the ticket is **drift**, and the next session (or teammate) builds on the stale ticket. This skill finds the drift and closes it, without asking first: the decisions were already the user's, and this only writes them down.

The **config** comes from its resolver: `python3 <harness>/scripts/harness_config.py <file>`, run from the checkout (`<harness>` is two levels above this skill's real directory: `realpath` the base directory, then `../..`), prints the path of `<file>` for this project. When it fails, stop and relay its message. Read its `tracker.md` first: where tickets live, their language, and the conventions for titles and bodies. Every tracker access goes through its operations (**read**, **search**, **edit**, **comment**, **create**, **create child**, **block**); never call the tracker any other way.

## 1. Collect the tickets in play

Every ticket this session fetched, created, edited, commented on, or named (in branch names, commits, PR bodies, the user's messages), plus the parent and sibling subtasks of each. If there are none, say so and stop.

## 2. Load their current state

**read** each ticket: full description, **every comment and threaded reply**, subtasks and dependencies. Decisions often live only in comments; a ticket is judged on body + comments, not body alone.

## 3. Build the decision ledger

Walk the whole conversation, start to finish, and list every **decision**: an answer to a grilling question, a rejected or replaced approach, a scope cut, a renamed concept, an acceptance criterion added or relaxed, a follow-up deferred, an ADR or glossary entry created. For implementation sessions, also read the session's commits: behaviour the code ended up with that the ticket does not describe is a decision too.

Classify each decision against the tickets:

- **aligned**: the ticket already says it (body or comment). No action of its own; if it lives only in a comment and that ticket's body gets rewritten anyway, the rewrite folds it in (step 4).
- **stale**: the ticket says something the session overturned. This includes a comment written earlier in the same session that a later decision superseded: the latest decision wins, and the stale comment would otherwise read as current.
- **missing**: the ticket is silent on it, and it bears on the ticket's scope, approach or acceptance criteria.
- **out of scope**: the ticket includes work the session dropped or deferred.
- **new ticket**: a follow-up the session surfaced that belongs to no existing ticket.
- **session-only**: a decision about this session's mechanics (naming a local variable, test order) that no ticket needs.
- **open**: a decision you can't classify, or a question the session left unresolved ("we'll see"). Whether and where to record it is the user's call, so it is never written; it goes to the report.

Done when every decision has a class and, for every class except aligned, session-only and open, a target ticket.

A change carries only what the session decided. Where writing it would force you to fill a gap (a default language, a recipient, a new section), leave that piece out and list it under open: once written, a guess in the ticket reads as a decision.

If nothing drifted, say the tracker is aligned, list the tickets checked, and stop. An aligned ticket needs no edit, so don't apply optional polish such as moving a comment into the body.

## 4. Apply

- **stale / missing**: **edit** the description, rewriting the affected part so it reads as the current truth, in the ticket's own language and structure. While rewriting it, fold in that ticket's decisions that so far live only in comments, so the body reads complete on its own; this rides along with the rewrite and never justifies an edit by itself. Replace stale text in place; the body has no "UPDATE:" trail.
- Then **comment** once per edited ticket, briefly naming what changed and why (the history the body no longer carries).
- **out of scope**: remove it from the body and record it in the comment. When the session named the ticket it moved to, add it there too.
- **new ticket**: **create** it following `tracker.md`'s conventions, linked to its origin ticket (**create child** when it belongs under the same parent, **block** when the session said one waits on the other).

## 5. Report

List each ticket touched, as a named link, with a one-line summary of what changed. Then list the **open** items, each with the ticket it would concern, for the user to decide.
