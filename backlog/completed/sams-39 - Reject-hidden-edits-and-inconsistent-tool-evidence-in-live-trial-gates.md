---
id: SAMS-39
title: Reject hidden edits and inconsistent tool evidence in live trial gates
status: Done
assignee: []
created_date: '2026-12-30T18:26:59Z'
updated_date: '2026-12-30T18:42:11Z'
field_updated_at:
  status: '2026-12-30T18:42:11.089Z'
  content: '2026-12-30T18:42:11.089Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 10000
workflow_history:
  - at: '2026-12-30T18:26:59Z'
    status: To Do
  - at: '2026-12-30T18:27:05Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T18:42:11Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M80, M81. An edit hidden on a turn boundary, a script command dressed as an answer wait and inconsistent start or completion events could wrongly pass the checker. A genuine CRLF skill read failed.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Cover contradictory or hidden events, missing pairs, unexpected file edits, repeated waits, inconsistent counts and extra injected guidance with failing tests, then reject at every affected gate.
- [x] #2 Validate genuine Codex PTY output and Claude skill loads while counting all visible bytes and commands.
- [x] #3 Keep host-issued questions and answer waits distinguishable and exclude them from routine work.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Rejected inconsistent event pairs, hidden edits, extra guidance and fake waits. Replayed sixteen synthetic signed-in Codex and Claude turns offline. All passed, including genuine terminal newlines and separately counted discovery interviews. The combined trace and workflow suite passed.
<!-- SECTION:FINAL_SUMMARY:END -->
