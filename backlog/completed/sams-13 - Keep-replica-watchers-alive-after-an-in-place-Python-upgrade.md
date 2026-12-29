---
id: SAMS-13
title: Keep replica watchers alive after an in-place Python upgrade
status: Done
assignee: []
created_date: '2026-12-28T23:48:43Z'
updated_date: '2026-12-29T00:01:32Z'
field_updated_at:
  content: '2026-12-29T00:01:32.235Z'
  status: '2026-12-29T00:01:32.235Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 3000
workflow_history:
  - at: '2026-12-28T23:48:43Z'
    status: In Progress
  - at: '2026-12-29T00:01:32Z'
    checked: {ac: [1, 2, 3]}
  - at: '2026-12-29T00:01:32Z'
    from: In Progress
    status: Done
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M24, M25. A running scanner can lose access to the previous Python standard library before the first message arrives. Git and synced imports loaded their timestamp parser on first use.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Reproduce first inbound import with the old standard library unavailable after scanner startup for both synced folders and Git.
- [x] #2 Preserve timestamp validation and import the payload exactly once without restarting the owner session.
- [x] #3 Verify macOS and Linux and keep idle scans free of extra probes.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
First arrival reproduced missing _strptime after initial idle scan on both transports. Verified the same timestamp validation, one import and no repeat for Git pairs, Git teams and sync on macOS and Linux. Only replica startup loads the parser. No extra idle work.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Load the wire timestamp parser at scanner startup so removal of the original standard library does not interrupt the first delivery.
<!-- SECTION:FINAL_SUMMARY:END -->
