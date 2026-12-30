---
id: SAMS-36
title: Reject watcher reuse after supervisor loss
status: Done
assignee: []
created_date: '2026-12-30T18:23:31Z'
updated_date: '2026-12-30T18:28:31Z'
field_updated_at:
  status: '2026-12-30T18:28:31.690Z'
  content: '2026-12-30T18:28:31.690Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 7000
workflow_history:
  - at: '2026-12-30T18:23:31Z'
    status: To Do
  - at: '2026-12-30T18:23:44Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T18:28:31Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M75. A locked scanner can survive a session guard while checking a replica. A recorded supervisor ID alone does not establish a working session.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Refuse a dead guard before an ordinary or combined restart can take work or report monitoring.
- [x] #2 Prove a stopped parent and a still-locked scanner cannot pass reuse and that a live replacement can recover the same message.
- [x] #3 Preserve verified login jobs, legacy handoff and working Claude ownership.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Both supervision modes report detection only when the parent has exited. The regression test holds a scanner record after its guard exits, proves start and update refuse intake, then recovers the unread request. The combined watcher suite passed 112 tests.
<!-- SECTION:FINAL_SUMMARY:END -->
