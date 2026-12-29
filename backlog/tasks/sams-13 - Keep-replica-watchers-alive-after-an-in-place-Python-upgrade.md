---
id: SAMS-13
title: Keep replica watchers alive after an in-place Python upgrade
status: In Progress
assignee: []
created_date: '2026-12-28T23:48:43Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 3000
workflow_history:
  - at: '2026-12-28T23:48:43Z'
    status: In Progress
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M24, M25. A running scanner can lose access to the previous Python standard library before the first message arrives. Git and synced imports loaded their timestamp parser on first use.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Reproduce first inbound import with the old standard library unavailable after scanner startup for both synced folders and Git.
- [ ] #2 Preserve timestamp validation and import the payload exactly once without restarting the owner session.
- [ ] #3 Verify macOS and Linux and keep idle scans free of extra probes.
<!-- AC:END -->
