---
name: Store Operations Code Review
description: Automatically review store portal pull requests and their updates
intent: Identify actionable defects in store operations changes before merge and communicate them to the author.
on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]
permissions:
  contents: read
  pull-requests: read
engine:
  id: copilot
  agent: store-operations-reviewer
  env:
    COPILOT_GITHUB_TOKEN: ${{ secrets.COPILOT_GITHUB_TOKEN }}
tools:
  github:
    mode: gh-proxy
    toolsets: [pull_requests, repos]
network:
  allowed: []
safe-outputs:
  submit-pull-request-review:
    max: 1
    allowed-events: [COMMENT]
strict: true
---

# Store Operations Pull Request Review

Follow the read-only review instructions in
`@.github/agents/store-operations-reviewer.agent.md`. Review the triggering pull
request's changes and relevant surrounding implementation and tests. Verify each
finding against the diff and repository context; do not make edits or claim to
have run tests.

Review only non-draft pull requests. Report confirmed, actionable defects with
severity, file and line, impact, and a concrete correction or test. Clearly
separate confirmed defects from risks and assumptions. If there are no findings,
say so and note what could not be verified.

Submit one comment-only review on the triggering pull request. Never approve or
request changes. Do not submit a review for a draft pull request; use `noop`
with a brief reason instead.
