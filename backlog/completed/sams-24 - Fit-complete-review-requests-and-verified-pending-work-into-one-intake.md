---
id: SAMS-24
title: Fit complete review requests and verified pending work into one intake
status: Done
assignee: []
created_date: '2026-12-29T21:17:54Z'
updated_date: '2026-12-29T21:20:08Z'
field_updated_at:
  status: '2026-12-29T21:20:08.569Z'
  content: '2026-12-29T21:20:08.569Z'
labels: []
dependencies: []
ordinal: 5000
workflow_history:
  - at: '2026-12-29T21:17:54Z'
    status: In Progress
  - at: '2026-12-29T21:20:08Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
R18. A moderate review hit the fixed preview limit, prompting a separate raw file read. Starting work can also require separate lookups for older pending tasks.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Fit an ordinary longer review in one bounded check without rereading the file.
- [x] #2 Preserve explicit limits, the batch cap, integrity and the idle shortcut.
- [x] #3 Expose pending work and prior completion evidence at startup from the same verified snapshot.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The described check fits complete medium reviews within its existing budget. Pending recovery verifies old bytes and exposes decision references and reserved replies. Fixed previews and quiet checks are unchanged.
<!-- SECTION:FINAL_SUMMARY:END -->
