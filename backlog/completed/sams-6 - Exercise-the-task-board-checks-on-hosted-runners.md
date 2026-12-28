---
id: SAMS-6
title: Exercise the task board checks on hosted runners
status: Done
assignee: []
created_date: '2026-12-28T14:38:45Z'
updated_date: '2026-12-28T14:39:25Z'
field_updated_at:
  status: '2026-12-28T14:39:25.346Z'
  content: '2026-12-28T14:39:25.347Z'
labels: []
milestone: m-0
dependencies: []
priority: medium
ordinal: 5000
workflow_history:
  - at: '2026-12-28T14:38:45Z'
    status: In Progress
  - at: '2026-12-28T14:39:25Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The active board test scans paths that the hosted suite image omits. Empty results hide misplaced completed tasks and the next open feedback item would fail to resolve.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Require the board configuration and include the tracked board in the hosted test context.
- [x] #2 Exercise both open and completed paths with Backlog.md and the portable guide checks.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Mirrored the hosted source selection, confirmed the missing board failed the guard and verified both active and completed tasks after including the tracked directory. The hosted suite enforces the same check without installing Backlog.md.
<!-- SECTION:FINAL_SUMMARY:END -->
