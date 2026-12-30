---
id: SAMS-33
title: Guard effort across Codex and Claude workflows
status: In Progress
assignee: []
created_date: '2026-12-30T16:40:31Z'
updated_date: '2026-12-30T16:41:31Z'
field_updated_at:
  status: '2026-12-30T16:41:31.842Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: task
ordinal: 5000
workflow_history:
  - at: '2026-12-30T16:40:31Z'
    status: To Do
  - at: '2026-12-30T16:41:31Z'
    from: To Do
    status: In Progress
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M56. A clean final result can hide extra guide reads, shell chains and helper scripts. Test agent choices and CLI behavior separately across the supported workflow families.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Keep a versioned coverage matrix for both CLIs, including setup and storage, routine work, maintenance, recovery, permissions, and exits. Identify prerequisites, exceptions and any missing live evidence.
- [ ] #2 Enforce tool, command and guidance budgets on complete traces. Reject script reads or creation, hidden work, malformed or incomplete evidence, redundant checks and avoidable escalation. Test the checker against inefficient and successful traces.
- [ ] #3 Exercise real scripts with disposable data and independent result checks. Separate simulated behavior, independent agent decisions and live CLI choices. Record concise, reproducible verification instructions and keep private traces outside Git.
<!-- AC:END -->
