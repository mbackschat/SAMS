---
id: SAMS-14
title: Require compatible resident jobs when adopting PATH lookup
status: In Progress
assignee: []
created_date: '2026-12-28T23:48:43Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 4000
workflow_history:
  - at: '2026-12-28T23:48:43Z'
    status: In Progress
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M26. Previously launched Codex guards can retain versioned Python commands across a software upgrade. Replica scanners can also retain obsolete lazy imports.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Do not claim automatic adoption for an older job that requires new resident code. Keep compatible upgrades automatic.
- [ ] #2 Exercise older and current registrations with verified ownership, guided handoff, unchanged messages and a working replacement.
- [ ] #3 Document the one-time transition separately from ordinary Python minor upgrades.
<!-- AC:END -->
