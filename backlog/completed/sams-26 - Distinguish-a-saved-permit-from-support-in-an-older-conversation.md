---
id: SAMS-26
title: Distinguish a saved permit from support in an older conversation
status: Done
assignee: []
created_date: '2026-12-29T22:05:28Z'
updated_date: '2026-12-29T22:08:04Z'
field_updated_at:
  status: '2026-12-29T22:08:04.747Z'
  content: '2026-12-29T22:08:04.748Z'
labels: []
dependencies: []
type: bug
ordinal: 1000
workflow_history:
  - at: '2026-12-29T22:05:28Z'
    status: In Progress
  - at: '2026-12-29T22:08:04Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
R21. The current skill could report PERMITTED on a folder whose intake predates saved permissions. The agent would ask again after a reset.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Report the compatibility boundary and update hint for a legacy folder without running its scripts.
- [x] #2 Prove the saved permission works after an upgrade and that role exceptions remain effective.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Show one upgrade hint when a local decision is saved for an older installation. Keep the saved scope and check it again on intake and publication. Verified a disposable upgrade with unchanged records and pending work.
<!-- SECTION:FINAL_SUMMARY:END -->
