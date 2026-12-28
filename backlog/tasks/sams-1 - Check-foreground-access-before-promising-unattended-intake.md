---
id: SAMS-1
title: Check foreground access before promising unattended intake
status: To Do
assignee: []
created_date: '2026-12-28T13:32:36Z'
labels: []
milestone: m-0
dependencies: []
references:
  - docs/FEEDBACK.md
  - scripts/mailbox_access.py
priority: high
type: bug
ordinal: 1000
workflow_history:
  - at: '2026-12-28T13:32:37Z'
    status: To Do
    author: Codex
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A9 and A10 came from different projects. Empty intake and a healthy watcher can both succeed while the next foreground state write fails. The reported approval timeouts do not establish the underlying cause. Preserve any previous assignment and distinguish a later failed intake.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Restage an empty inbox and an already pending assignment independently with a matched watcher, then deny normal writes on arrival.
- [ ] #2 Join and resume surface a real write failure before claiming unattended readiness. Identify the affected location and a narrow remedy without changing permissions.
- [ ] #3 A failed intake leaves IDs and earlier work recoverable. Restored access takes the arrival once and sends one authorized reply.
- [ ] #4 Keep read-only diagnostics and ordinary check costs unchanged. Document what one approved command proves.
<!-- AC:END -->
