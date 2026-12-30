---
id: SAMS-34
title: Distinguish work holds from monitoring pauses during recovery
status: Done
assignee: []
created_date: '2026-12-30T17:46:57Z'
updated_date: '2026-12-30T17:55:40Z'
field_updated_at:
  status: '2026-12-30T17:55:40.377Z'
  content: '2026-12-30T17:55:40.377Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 6000
workflow_history:
  - at: '2026-12-30T17:46:57Z'
    status: To Do
  - at: '2026-12-30T17:47:05Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T17:55:40Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M66. A fresh operator reported a surviving watcher as unarmed because a note held unrelated work. Guarded intake stopped before giving any watcher state. Help agents preserve task holds while completing a separately requested re-arm.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A note review reports observed health before intake without authorizing the note, pausing an existing job, or declaring readiness.
- [x] #2 Keep a clear work hold in effect and use one exact reviewed token to verify monitoring. Stop on ambiguous instructions, actual pauses, and foreign ownership.
- [x] #3 Exercise stopped and surviving watchers and verify fresh decisions against an unrelated hold.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Review now states whether the watcher survived and clarifies that a hold on work still allows authorized monitoring. Fresh operators preserved a task hold and pending requests while restoring or reusing the verified job. A later notice arrived once, and the disposable supervisor and child both exited.
<!-- SECTION:FINAL_SUMMARY:END -->
