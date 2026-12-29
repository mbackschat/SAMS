---
id: SAMS-20
title: Select a compatible Codex notification interpreter on the current PATH
status: Done
assignee: []
created_date: '2026-12-29T20:58:03Z'
updated_date: '2026-12-29T21:03:07Z'
field_updated_at:
  status: '2026-12-29T21:03:07.193Z'
  content: '2026-12-29T21:03:07.193Z'
labels: []
dependencies: []
ordinal: 1000
workflow_history:
  - at: '2026-12-29T20:58:03Z'
    status: In Progress
  - at: '2026-12-29T21:03:07Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M39. An older default python3 forced diagnosis and a second launch despite an available compatible interpreter.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Choose a suitable interpreter on PATH without changing unrelated tool resolution or storing tool paths.
- [x] #2 Prove fallback, explicit opt-out, integrity checks and no duplicate submission after a failure.
- [x] #3 Test startup, diagnosis and delivery with different PATH orders.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The Codex adapter and its diagnostic now choose a compatible later python3 before delivery. Mixed-version PATH tests, an offline two-interpreter probe, explicit idle-only operation and queue isolation passed.
<!-- SECTION:FINAL_SUMMARY:END -->
