---
id: SAMS-50
title: Explain a refused named inbox without probing other conversations
status: Done
assignee: []
created_date: '2027-01-01T12:32:32Z'
updated_date: '2027-01-01T12:39:11Z'
field_updated_at:
  status: '2027-01-01T12:39:11.046Z'
  content: '2027-01-01T12:39:11.046Z'
labels: []
milestone: m-2
dependencies: []
priority: high
type: bug
ordinal: 2000
workflow_history:
  - at: '2027-01-01T12:32:32Z'
    status: To Do
  - at: '2027-01-01T12:32:39Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T12:39:11Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M143. A signed-in agent followed a generic missing, suspended or differently owned error with a project-wide overview. Diagnose only the selected binding from the existing lookup.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Identify a suspended binding only for its owner. Missing and differently owned names return the same safe diagnostic, before any folder or inbox access.
- [x] #2 Cover run and watch with disposable bindings including another owner’s suspended binding. Preserve all records.
- [x] #3 Verify that a fresh blocked alias trial can finish after the single refusal and keep evidence of excess probes.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
The overview deliberately masks names from other sessions. Distinguishing a guessed name from an unregistered one would undermine this. State the reason only for the current owner.

Synthetic run and watch cases covered unavailable folders, unknown names and active or suspended foreign bindings. Both signed-in clients stopped after the refusal without inspecting another inbox. Claude met the budget. The Codex trial still included preliminary project reads, tracked in SAMS-49.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Diagnose a suspension under the existing registry lock, after checking session ownership. No alias fallback, lease or message access is needed.
<!-- SECTION:FINAL_SUMMARY:END -->
