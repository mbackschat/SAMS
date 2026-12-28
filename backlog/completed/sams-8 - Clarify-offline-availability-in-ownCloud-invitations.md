---
id: SAMS-8
title: Clarify offline availability in ownCloud invitations
status: Done
assignee: []
created_date: '2026-12-28T15:02:45Z'
updated_date: '2026-12-28T15:04:16Z'
field_updated_at:
  status: '2026-12-28T15:04:16.793Z'
  content: '2026-12-28T15:04:16.793Z'
labels: []
milestone: m-0
dependencies: []
priority: high
ordinal: 5000
workflow_history:
  - at: '2026-12-28T15:02:45Z'
    status: In Progress
  - at: '2026-12-28T15:04:16Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
S18. A blind test agent interpreted Keep offline as disconnecting from the network. The folder needs ongoing sync and locally readable files.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The invitation explicitly keeps synchronization active with files available offline.
- [x] #2 A complete ownCloud setup stays within the command and output budgets.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The invitation explicitly keeps files synchronized for offline use. The provider-specific command test covers both clients and verifies the entire setup output fits in 1 KiB.
<!-- SECTION:FINAL_SUMMARY:END -->
