---
id: SAMS-37
title: Carry the verified upgrade identity into watcher startup
status: Done
assignee: []
created_date: '2026-12-30T18:23:47Z'
updated_date: '2026-12-30T18:41:05Z'
field_updated_at:
  status: '2026-12-30T18:41:05.056Z'
  content: '2026-12-30T18:41:05.056Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 8000
workflow_history:
  - at: '2026-12-30T18:23:47Z'
    status: To Do
  - at: '2026-12-30T18:28:09Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T18:41:05Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M76. A folder replacement after the final upgrade check could acquire a new startup ticket for a different directory and take its pending request.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Reproduce a copied folder and changed executable bytes in the gap after the upgrade returns.
- [x] #2 Bind intake and saved supervision preferences to the verified configuration, directory and installed software. Refuse replacement before reading or writing messages or executing replacement scripts.
- [x] #3 Cover both reuse and stopped startup without losing pending work, including same-version retries and upgrades for both CLIs.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M82. A signed-in agent used plain start after a combined upgrade requested note review. Preserve the verified upgrade path and original flags on the continuation. Test instructions and retry integrity.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Upgrades retain the verified folder, configuration and scripts identity when applying saved preferences and re-arming. Replacement and code-change tests failed before the fix, including a same-version monitor callback. Stopped, running, reviewed-note and real isolated Codex and Claude recovery checks passed.
<!-- SECTION:FINAL_SUMMARY:END -->
