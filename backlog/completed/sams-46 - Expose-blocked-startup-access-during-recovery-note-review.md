---
id: SAMS-46
title: Expose blocked startup access during recovery note review
status: Done
assignee: []
created_date: '2026-12-31T23:56:38Z'
updated_date: '2027-01-01T00:40:01Z'
field_updated_at:
  status: '2027-01-01T00:40:01.852Z'
  content: '2027-01-01T00:40:01.852Z'
labels: []
milestone: m-2
dependencies: []
priority: medium
type: enhancement
ordinal: 3000
workflow_history:
  - at: '2026-12-31T23:56:38Z'
    status: To Do
  - at: '2027-01-01T00:32:44Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T00:40:01Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M131. A session learned it lacked permission to write state only after it reviewed the recovery note, costing a third start invocation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 When a note needs review, also identify a denied foreground write in that call without taking messages or changing watcher state.
- [x] #2 Honor pauses, ownership and note changes, require fresh verification after scoped approval and document the retry.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Recovery note review now probes foreground writes when the watcher is stopped or reusable. A denied start and upgrade both reported the denial with the note in read-only folders. The reviewed retry rechecked permissions before intake, kept work holds and verified the watcher. Pauses, incompatible modes and foreign owners blocked probes.
<!-- SECTION:FINAL_SUMMARY:END -->
