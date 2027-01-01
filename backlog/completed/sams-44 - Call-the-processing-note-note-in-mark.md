---
id: SAMS-44
title: Call the processing note --note in mark
status: Done
assignee: []
created_date: '2026-12-31T23:56:37Z'
updated_date: '2027-01-01T00:03:49Z'
field_updated_at:
  status: '2027-01-01T00:03:49.809Z'
  content: '2027-01-01T00:03:49.809Z'
labels: []
milestone: m-2
dependencies: []
priority: medium
type: enhancement
ordinal: 1000
workflow_history:
  - at: '2026-12-31T23:56:38Z'
    status: To Do
  - at: '2026-12-31T23:56:38Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T00:03:49Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M128. The reference flag looks like a link or a reply. Give processing notes a plain name and preserve earlier scripts.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Accept --note for every single mark including cancellation, keep --ref compatible and reject ambiguous input.
- [x] #2 Show when to mark or reply in compact guidance and exercise the documented command in both CLI trace formats.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Made --note the documented mark option while keeping --ref and the saved record format. Verified single marks, no publication, cancellation, both workflow trace formats and the bounded guides.
<!-- SECTION:FINAL_SUMMARY:END -->
