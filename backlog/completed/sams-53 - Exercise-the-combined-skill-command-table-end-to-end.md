---
id: SAMS-53
title: Exercise the combined skill command table end to end
status: Done
assignee: []
created_date: '2027-01-01T13:15:59Z'
updated_date: '2027-01-01T13:17:38Z'
field_updated_at:
  status: '2027-01-01T13:17:38.631Z'
  content: '2027-01-01T13:17:38.631Z'
labels: []
milestone: m-2
dependencies: []
priority: medium
type: bug
ordinal: 1000
workflow_history:
  - at: '2027-01-01T13:15:59Z'
    status: To Do
  - at: '2027-01-01T13:16:07Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T13:17:38Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M150. The exchange rehearsal searched for four obsolete inline snippets, leaving the new command table untested end to end.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Execute the documented prefix and required arguments for send, check, reply and both marking forms in a temporary conversation.
- [x] #2 Check receipts and remaining counts without help, source inspection or a status follow-up.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The rehearsal runs the actual command prefix and required arguments, including both mark forms. It verifies the returned counts, prior and new receipt bytes, and exact pending record without an extra SAMS command.
<!-- SECTION:FINAL_SUMMARY:END -->
