---
name: Store Operations Documentation Audit
description: Check the main branch documentation after every push
intent: Keep store operations setup and usage documentation aligned with the repository.
on:
  push:
    branches: [main]
permissions:
  contents: read
engine:
  id: copilot
  agent: store-operations-coordinator
  env:
    COPILOT_GITHUB_TOKEN: ${{ secrets.COPILOT_GITHUB_TOKEN }}
tools:
  github:
    mode: gh-proxy
    toolsets: [repos]
network:
  allowed: []
safe-outputs:
  create-issue:
    max: 1
strict: true
---

# Store Operations Documentation Audit

Use the Store Operations Coordinator agent as a read-only auditor. Inspect the
repository tree at the triggering commit on `main`, including the README and any
other relevant documentation. Compare the documented setup, configuration,
authentication, API behavior, database usage, and test commands with the current
repository implementation.

Report only specific, verifiable documentation gaps or inaccuracies. Cite the
affected paths and the evidence that supports each finding. Do not edit files,
delegate work, or report speculative improvements. If there are confirmed gaps,
create one concise issue with the findings and a link to this commit. If the
documentation is accurate and sufficiently complete, use `noop` and state that
no actionable gaps were found.
