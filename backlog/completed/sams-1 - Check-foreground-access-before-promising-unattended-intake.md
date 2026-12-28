---
id: SAMS-1
title: Check foreground access before promising unattended intake
status: Done
assignee: []
created_date: '2026-12-28T13:32:36Z'
updated_date: '2026-12-28T13:47:30Z'
field_updated_at:
  status: '2026-12-28T13:47:30.874Z'
  content: '2026-12-28T13:47:30.874Z'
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
    author: Codex
    status: To Do
  - at: '2026-12-28T13:36:34Z'
    from: To Do
    status: In Progress
  - at: '2026-12-28T13:47:30Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A9 and A10 came from different projects. Empty intake and a healthy watcher can both succeed while the next foreground state write fails. The reported approval timeouts do not establish the underlying cause. Preserve any previous assignment and distinguish a later failed intake.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Restage an empty inbox and an already pending assignment independently with a matched watcher, then deny normal writes on arrival.
- [x] #2 Join and resume surface a real write failure before claiming unattended readiness. Identify the affected location and a narrow remedy without changing permissions.
- [x] #3 A failed intake leaves IDs and earlier work recoverable. Restored access takes the arrival once and sends one authorized reply.
- [x] #4 Keep read-only diagnostics and ordinary check costs unchanged. Document what one approved command proves.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Isolated reproductions found that a matched watcher and empty check can succeed under denied writes. Next, exercise the normal startup path and recovery with a current pending assignment and a fresh arrival.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The startup watcher check tests local state writes in the foreground. The Codex sandbox rehearsal caught a denial with a running watcher and passed in a writable session. Isolated arrival tests preserved older pending work and recovered one reply. The original timeout cause is unknown. See tests/test_unattended.py and tests/test_codex_busy.py.
<!-- SECTION:FINAL_SUMMARY:END -->
