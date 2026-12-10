export const meta = {
  name: 'pr-review-team',
  description: 'Review and publish the pull requests the user handed to the AI: one clean-context team per PR or stack',
  phases: [
    { title: 'Prepare', detail: 'gather the context pr-review steps 2-3 ask for' },
    { title: 'Review', detail: 'code-reviewer, one context per PR or per stack' },
    { title: 'Publish', detail: 'pr-review steps 5-6, then submit_review.py' },
  ],
}

const PR_REVIEW = '~/.claude/skills/pr-review/SKILL.md'
const SUBMIT = '~/.claude/skills/pr-review/scripts/submit_review.py'
const { groups, allowApprove } = args

const PREPARED = {
  type: 'object',
  properties: {
    prs: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          number: { type: 'number' },
          inputBlock: { type: 'string', description: 'the code-reviewer input block, every field filled' },
          ticket: { type: 'string', description: 'ticket id and URL, or "none"' },
        },
        required: ['number', 'inputBlock', 'ticket'],
      },
    },
  },
  required: ['prs'],
}

const PUBLISHED = {
  type: 'object',
  properties: {
    prs: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          number: { type: 'number' },
          event: { type: 'string', enum: ['APPROVE', 'COMMENT', 'NOT_PUBLISHED'] },
          reviewUrl: { type: 'string' },
          comments: { type: 'number' },
          blocking: { type: 'number' },
          leftOut: { type: 'number' },
          summary: { type: 'string', description: 'one sentence in Spanish for the user: what the review says' },
        },
        required: ['number', 'event', 'comments', 'blocking', 'summary'],
      },
    },
  },
  required: ['prs'],
}

const describe = g =>
  g.prs.map(p => `- #${p.number} ${p.title} (@${p.author}) ${p.url} · base \`${p.base}\` · head \`${p.head}\` @ ${p.headSha}`).join('\n')

const stackNote = g =>
  g.kind !== 'stack'
    ? ''
    : `\nThese PRs form a stack, listed bottom-up. Each PR's diff is against the PR below it (its base branch), never against master.` +
      (g.stackContext.length
        ? ` Below them sit ${g.stackContext.map(p => `#${p.number} (${p.url})`).join(', ')}: context only, not under review.`
        : '')

const preparePrompt = g => `Prepare the review of these pull requests in ${g.repo} (local clone: ${g.localPath}).
${describe(g)}${stackNote(g)}

Read ${PR_REVIEW} and do its steps 2 and 3 for each PR, without changing the workspace: the heads were already fetched, so check each one with \`git cat-file -e <sha>\` and fetch with the version-control tool the harness config names only if it is missing. Then fill the code-reviewer input block (the Input section of ~/.claude/agents/code-reviewer.md) for each PR: Repo, Base (the merge-base sha of the PR's base branch and its head), Diff, Intent, Acceptance criteria from the ticket, Context with the prior discussion quoted with its author, Standards (the AGENTS.md files that govern the touched paths), Checks from \`gh pr checks\`, Security per pr-review step 4.`

const reviewPrompt = (g, prepared) =>
  g.prs.length === 1
    ? prepared.prs[0].inputBlock
    : `You review a stack of ${g.prs.length} pull requests together, so a finding can use what the other PRs in the stack do. Review each one with its own input block below, and reply with one section per PR headed \`## PR #<n>\`, each in your Reply format. A finding belongs to the PR whose diff introduces the line.${stackNote(g)}

${prepared.prs.map(p => `## PR #${p.number}\n${p.inputBlock}`).join('\n\n')}`

const publishPrompt = (g, prepared, review) => `The user handed these pull requests in ${g.repo} (local clone: ${g.localPath}) to you to review and publish without showing them the draft first.
${describe(g)}${stackNote(g)}

Tickets: ${prepared.prs.map(p => `#${p.number} → ${p.ticket}`).join('; ')}

The code-reviewer agent replied:

${review}

Read ${PR_REVIEW} and do its steps 1, 5 and 6 for each PR: check every finding yourself at the cited line, label it with the table, write the comments in the user's voice and pick the event. ${allowApprove ? 'The event rule of step 6 stands: APPROVE when no comment is blocking.' : 'The event is always COMMENT: never APPROVE.'}

Step 7 changes: the user already chose to publish, so do not ask. Right before submitting each PR, run \`gh pr view <n> --repo ${g.repo} --json state,headRefOid\`: when the PR is no longer OPEN or its head is no longer the sha above, do not submit it; report it NOT_PUBLISHED and say in the summary which of the two happened. Write each PR's payload to a JSON file in your scratchpad and run \`python3 ${SUBMIT} --repo ${g.repo} --pr <n> --payload <file>\`, bottom-up for a stack. When the script rejects the payload, fix it and run it again; when it prints warning: lines, cut and run it again. Otherwise report NOT_PUBLISHED for a PR only when the review is unusable (the reviewer reply is missing or does not cover that PR), and say why in the summary.`

const results = await pipeline(
  groups,
  g => agent(preparePrompt(g), { label: `prepare:${g.id}`, phase: 'Prepare', schema: PREPARED }),
  (prepared, g) =>
    agent(reviewPrompt(g, prepared), { label: `review:${g.id}`, phase: 'Review', agentType: 'code-reviewer' })
      .then(review => ({ prepared, review })),
  ({ prepared, review }, g) => {
    if (!review) throw new Error(`no review for ${g.id}`)
    return agent(publishPrompt(g, prepared, review), { label: `publish:${g.id}`, phase: 'Publish', schema: PUBLISHED })
  },
)

return groups.map((g, i) => ({ group: g.id, repo: g.repo, result: results[i] ?? 'failed' }))
