---
id: SAMS-23
title: >-
  Keep routine SAMS actions to one command per decision and measure agent
  behavior
status: Done
assignee: []
created_date: '2026-12-29T20:58:03Z'
updated_date: '2026-12-29T22:03:21Z'
field_updated_at:
  content: '2026-12-29T22:03:21.172Z'
  status: '2026-12-29T22:03:21.172Z'
labels: []
dependencies: []
ordinal: 4000
workflow_history:
  - at: '2026-12-29T20:58:03Z'
    status: In Progress
  - at: '2026-12-29T22:03:21Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M41, R18. Count actual agent calls and outputs for each workflow including status, pause and existing setup. Longer requests incurred a second read.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Move repeatable bookkeeping into scripts and preserve decisions and integrity checks.
- [x] #2 Bound output and test with longer messages and recovery cases.
- [x] #3 Measure independent model choices and reject extra calls, compound commands and false readiness.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Independent MEDIUM and HIGH agents used one skill read then one launch, status and pause each took one command. With a saved decision both fresh sessions recovered one review and replied to a second without prompting. Verify the budgets against complete traces separately from interactive job results and token estimates.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Measured separate fresh agent runs for startup, reuse, status, pause and recovery after context loss. Integrated strict operation budgets and interactive CLI evidence. Count initial guidance, exceptional recovery, diagnostics and runtime overhead separately from successful actions. Independent agents verified the two-command reply path without repeat questions.
<!-- SECTION:FINAL_SUMMARY:END -->
