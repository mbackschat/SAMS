---
id: SAMS-47
title: Show the one-command final reply in the playbook
status: Done
assignee: []
created_date: '2027-01-01T00:01:24Z'
updated_date: '2027-01-01T00:04:52Z'
field_updated_at:
  status: '2027-01-01T00:04:52.775Z'
  content: '2027-01-01T00:04:52.775Z'
labels: []
milestone: m-2
dependencies: []
priority: medium
type: docs
ordinal: 4000
workflow_history:
  - at: '2027-01-01T00:01:24Z'
    status: To Do
  - at: '2027-01-01T00:03:50Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T00:04:52Z'
    from: In Progress
    status: Done
    checked: {ac: [1]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M132. Two examples split a final answer from its completion, teaching agents an unnecessary extra command and leaving an avoidable interruption window.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Both playbook examples use reply --complete when a response finishes work. Keep round-trip verification, independent completion without a response and runnable examples.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Teach reply --complete from the first attempt and keep an independent mark for a reply requiring no answer. Verified both examples and ran the relocated session with each local storage mode.
<!-- SECTION:FINAL_SUMMARY:END -->
