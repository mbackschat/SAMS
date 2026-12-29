---
id: SAMS-28
title: Distinguish a failed pause from a stopped watcher
status: Done
assignee: []
created_date: '2026-12-29T22:32:15Z'
updated_date: '2026-12-29T22:42:20Z'
field_updated_at:
  status: '2026-12-29T22:42:20.799Z'
  content: '2026-12-29T22:42:20.799Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 1000
workflow_history:
  - at: '2026-12-29T22:32:15Z'
    status: In Progress
  - at: '2026-12-29T22:42:20Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M47. In an upgrade rehearsal a pre-update owner stayed active after a pause request. The error started with Mailbox stopped and could imply the watcher had exited.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Report an unsuccessful command without claiming the monitor stopped, including when a different session owns it.
- [x] #2 For verified older or externally managed jobs that cannot pause cooperatively, identify the running state, missing pause and safe next step. Do not stop or change them.
- [x] #3 Confirm PAUSED stopped only after actual shutdown and verify the saved pause survives a new start. Cover the upgrade path.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The CLI identifies the failed command. An owner with an older monitor sees the running state and how to finish the pause. A two-owner upgrade from 1.21.0 preserved the original jobs and records. An attempted pause left both jobs running. After the owner stopped its verified job a repeated pause prevented reactivation and the peer kept monitoring.
<!-- SECTION:FINAL_SUMMARY:END -->
