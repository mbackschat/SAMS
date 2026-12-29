---
id: SAMS-25
title: Drain the test terminal when a runtime assertion fails
status: Done
assignee: []
created_date: '2026-12-29T21:59:49Z'
updated_date: '2026-12-29T22:01:03Z'
field_updated_at:
  status: '2026-12-29T22:01:03.140Z'
  content: '2026-12-29T22:01:03.141Z'
labels: []
dependencies: []
type: bug
ordinal: 5000
workflow_history:
  - at: '2026-12-29T21:59:49Z'
    status: In Progress
  - at: '2026-12-29T22:01:03Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M44. A failed interactive check hit a second timeout while the disposable terminal was unwinding. Ensure cleanup can release a foreground process with a full output buffer.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Reproduce a child blocked on final output and collect its real exit.
- [x] #2 Preserve the original failure and ensure the disposable process exits.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Drain foreground output during exceptional teardown. A controlled large final write now returns the expected exit code without the harness killing the child.
<!-- SECTION:FINAL_SUMMARY:END -->
