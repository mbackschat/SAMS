---
id: SAMS-51
title: Distinguish shell control flow from counted commands in agent trials
status: Done
assignee: []
created_date: '2027-01-01T13:01:53Z'
updated_date: '2027-01-01T13:03:46Z'
field_updated_at:
  status: '2027-01-01T13:03:46.989Z'
  content: '2027-01-01T13:03:46.989Z'
labels: []
milestone: m-2
dependencies: []
priority: medium
type: bug
ordinal: 1000
workflow_history:
  - at: '2027-01-01T13:01:53Z'
    status: To Do
  - at: '2027-01-01T13:01:58Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T13:03:46Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M148. Counting separators treated shell keywords in a rejected guidance probe as extra commands, even when a branch was skipped.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Keep shell calls and simple literal chains measurable on both clients. Never include conditional or loop keywords in an exact command count.
- [x] #2 Reject the extra work, preserve the approved project read and literal message bodies, and document unknown counts.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Conditional probes and loops fail the effort check without a fabricated command count. Verified both trace formats, replayed the original failing probe and checked that a permitted project read and literal results still pass.
<!-- SECTION:FINAL_SUMMARY:END -->
