---
id: SAMS-14
title: Require compatible resident jobs when adopting PATH lookup
status: Done
assignee: []
created_date: '2026-12-28T23:48:43Z'
updated_date: '2026-12-29T00:40:59Z'
field_updated_at:
  content: '2026-12-29T00:40:59.658Z'
  status: '2026-12-29T00:40:59.658Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 4000
workflow_history:
  - at: '2026-12-28T23:48:43Z'
    status: In Progress
  - at: '2026-12-29T00:40:59Z'
    checked: {ac: [1, 2, 3]}
  - at: '2026-12-29T00:40:59Z'
    from: In Progress
    status: Done
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M26. Previously launched Codex guards can retain versioned Python commands across a software upgrade. Replica scanners can also retain obsolete lazy imports.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Do not claim automatic adoption for an older job that requires new resident code. Keep compatible upgrades automatic.
- [x] #2 Exercise older and current registrations with verified ownership, guided handoff, unchanged messages and a working replacement.
- [x] #3 Document the one-time transition separately from ordinary Python minor upgrades.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M26, M31, M32, M33. A disposable folder using the published 1.20.0 software reproduced an upgrade retaining the previous Codex command. Verified an owner-only restart with an unchanged Claude collector and waiter, preserved pending work and subsequent messages both ways. Replayed older Git and sync records. Covered unversioned jobs, a prior supervisor relaunching the new scanner, a peer exiting during a native adapter pause, current-file diagnostics from both participants and queued notice evidence after moving the staged software.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Coordinate only incompatible resident jobs, recheck parked peers at replacement and preserve current delivery evidence without importing live folder code.
<!-- SECTION:FINAL_SUMMARY:END -->
