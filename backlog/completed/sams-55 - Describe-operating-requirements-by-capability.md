---
id: SAMS-55
title: Describe operating requirements by capability
status: Done
assignee: []
created_date: '2027-01-01T16:28:35Z'
updated_date: '2027-01-01T16:48:10Z'
field_updated_at:
  status: '2027-01-01T16:48:10.262Z'
  content: '2027-01-01T16:48:10.262Z'
labels: []
dependencies: []
priority: medium
type: bug
ordinal: 1000
workflow_history:
  - at: '2027-01-01T16:28:35Z'
    status: To Do
  - at: '2027-01-01T16:28:41Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T16:48:10Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M152, M153. Remove vague upgrade prerequisites from normal use and keep version-specific migration guidance in the update instructions.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The README and playbook explain permit storage and UPGRADE_REQUIRED without requiring a blanket update.
- [x] #2 Audit the operating guides, skill and adapter instructions for change history. Replace historical shorthand with observable behavior while preserving recovery and migration guidance.
- [x] #3 Add regression checks and verify the corresponding commands, examples and guide links.
- [x] #4 Align user-facing help and diagnostics with the guides, including permit all, without changing CLI behavior or adding lookups.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
The permit all output also tells people to update older folders without checking any folder. Invitations, alias help and watcher errors use similar shorthand. Retain the action and name the observed condition.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Describe what each operation needs. Permit guidance identifies UPGRADE_REQUIRED and explains that a saved grant carries over. Watcher, cloud and CLI instructions use observable conditions. Verified command examples, recovery, local links and both simulated client traces. A disposable mixed-version check confirmed that a supported conversation can use a permit without an upgrade.
<!-- SECTION:FINAL_SUMMARY:END -->
