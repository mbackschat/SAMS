---
id: SAMS-10
title: Bound initial local Git history separately from routine checkpoints
status: Done
assignee: []
created_date: '2026-12-28T15:11:29Z'
updated_date: '2026-12-28T15:13:58Z'
field_updated_at:
  status: '2026-12-28T15:13:58.828Z'
  content: '2026-12-28T15:13:58.829Z'
labels: []
milestone: m-0
dependencies: []
priority: high
ordinal: 5000
workflow_history:
  - at: '2026-12-28T15:11:29Z'
    status: In Progress
  - at: '2026-12-28T15:13:58Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
G8. Three history tests failed in initial setup, before send or intake, with Git deadline exceeded. The whole baseline including its filesystem work consumed the short routine budget. Determine a bounded setup policy and verify recovery without changing ordinary send behavior.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Reproduce a slow initial snapshot and a second case of interrupted adoption with deterministic clocks.
- [x] #2 Setup has a bounded allowance for initial history. Ordinary checkpoints retain their deadline and delivery guarantees.
- [x] #3 On true expiration, rerunning the same setup preserves the identity, existing data and a single baseline.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
A controlled delay reproduced expiration before initial publication. Initial and roster snapshots now have a separate Git budget. Ordinary sends still succeed with HISTORY_PENDING during slow checkpoints. A true expiry preserves the original state, and repeating setup creates one baseline.
<!-- SECTION:FINAL_SUMMARY:END -->
