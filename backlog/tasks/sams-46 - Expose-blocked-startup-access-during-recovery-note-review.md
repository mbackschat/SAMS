---
id: SAMS-46
title: Expose blocked startup access during recovery note review
status: To Do
assignee: []
created_date: '2026-12-31T23:56:38Z'
labels: []
milestone: m-2
dependencies: []
priority: medium
type: enhancement
ordinal: 3000
workflow_history:
  - at: '2026-12-31T23:56:38Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M131. A session learned it lacked permission to write state only after it reviewed the recovery note, costing a third start invocation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 When a note needs review, also identify a denied foreground write in that call without taking messages or changing watcher state.
- [ ] #2 Honor pauses, ownership and note changes, require fresh verification after scoped approval and document the retry.
<!-- AC:END -->
