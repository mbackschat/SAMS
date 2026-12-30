---
id: SAMS-42
title: Preserve requested idle delivery after supervisor loss
status: Done
assignee: []
created_date: '2026-12-30T19:46:43Z'
updated_date: '2026-12-30T20:13:17Z'
field_updated_at:
  status: '2026-12-30T20:13:17.829Z'
  content: '2026-12-30T20:13:17.829Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 6000
workflow_history:
  - at: '2026-12-30T19:46:43Z'
    status: To Do
  - at: '2026-12-30T19:46:50Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T20:13:17Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M107. A scanner can outlive its Codex supervisor. Monitoring status correctly withdraws delivery claims, but a pause then loses a user-selected queue-only preference. Keep policy independent of observed transport capability.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Reproduce the lost preference with a still-locked scanner and an exited guard. Keep status detection-only with no current delivery claim.
- [x] #2 On a matching pause save the explicit queue-only choice from the verified record. Do not turn a missing client or observed fallback into a saved preference. Verify the resumed mode and ownership.
- [x] #3 Reject lost-parent generation guards for notice intake and the Codex queue warning exception. Allow live guards and standalone watchers to retain their established behavior.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M108. Check watcher generations centrally. A dead parent must not validate queue resume warnings or permit a guarded check, even while the scanner record remains locked. A matching pause must remain available.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
A verified scanner record now preserves only deliberate idle delivery across pause. A lost session guard or login supervisor invalidates stale intake and queue warning evidence. Reproduced both failure modes and verified matching resume, fallback behavior and ownership with disposable monitors.
<!-- SECTION:FINAL_SUMMARY:END -->
