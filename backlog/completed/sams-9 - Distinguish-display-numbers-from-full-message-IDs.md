---
id: SAMS-9
title: Distinguish display numbers from full message IDs
status: Done
assignee: []
created_date: '2026-12-28T15:02:45Z'
updated_date: '2026-12-28T15:11:28Z'
field_updated_at:
  status: '2026-12-28T15:11:28.984Z'
  content: '2026-12-28T15:11:28.984Z'
labels: []
milestone: m-0
dependencies: []
priority: high
ordinal: 6000
workflow_history:
  - at: '2026-12-28T15:02:46Z'
    status: To Do
  - at: '2026-12-28T15:04:17Z'
    from: To Do
    status: In Progress
  - at: '2026-12-28T15:11:28Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
R16. A blind test agent chose the per-sender display number for a reply when the scenario did not supply the full message ID. Guide agents to use the exact key and make a failed lookup actionable.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The skill and quickstart distinguish display numbers from full IDs within their budgets.
- [x] #2 A display number cannot select either of two senders with the same number. Diagnostics point to the full ID and the correct reply completes once.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The skill and quickstart require full IDs. Failed delivery lookups explain how to choose one. Two senders can both have Message #1 without ambiguity or accidental publication. An independent agent chose the correct full ID on the revised example.
<!-- SECTION:FINAL_SUMMARY:END -->
