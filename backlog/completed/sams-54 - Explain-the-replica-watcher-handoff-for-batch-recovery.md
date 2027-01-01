---
id: SAMS-54
title: Explain the replica watcher handoff for batch recovery
status: Done
assignee: []
created_date: '2027-01-01T15:19:30Z'
updated_date: '2027-01-01T15:21:01Z'
field_updated_at:
  status: '2027-01-01T15:21:01.963Z'
  content: '2027-01-01T15:21:01.963Z'
labels: []
milestone: m-2
dependencies: []
priority: high
type: bug
ordinal: 1000
workflow_history:
  - at: '2027-01-01T15:19:30Z'
    status: To Do
  - at: '2027-01-01T15:19:46Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T15:21:01Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M151. The upgrade helper and README only describe older Python handoffs. Remote Git and synced watchers predating batch recovery also require a restart even on 1.23.0.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Distinguish remote Git, OneDrive and ownCloud handoffs from a compatible shared folder in the upgrade instructions.
- [x] #2 Prove the old replica watcher must stop before replacement, the owner can restart, and compatible watchers remain active.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The README, playbook and upgrade guide identify the one-time restart for replica watchers that cannot recover batches. Verified refusal before replacement, restart by the owner and continued operation of compatible jobs.
<!-- SECTION:FINAL_SUMMARY:END -->
