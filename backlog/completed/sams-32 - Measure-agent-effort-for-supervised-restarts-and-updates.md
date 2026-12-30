---
id: SAMS-32
title: Measure agent effort for supervised restarts and updates
status: Done
assignee: []
created_date: '2026-12-30T16:13:15Z'
updated_date: '2026-12-30T18:07:52Z'
field_updated_at:
  status: '2026-12-30T18:07:52.470Z'
  content: '2026-12-30T18:07:52.470Z'
labels: []
milestone: m-1
dependencies:
  - SAMS-31
priority: high
type: task
ordinal: 4000
workflow_history:
  - at: '2026-12-30T16:13:15Z'
    status: To Do
  - at: '2026-12-30T17:30:59Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T18:07:52Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M54, M55. The routine trace checker expects a Codex session guard and omits the supervised recovery path with a saved note. A successful result can hide repeated calls, source searches, inline Python and file edits. Measure the complete agent turn and verify the resulting processes independently.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Measure fresh MEDIUM and HIGH agent decisions independently from scripted CLI simulations. Count skill reads, mandatory project reads, SAMS commands, chained actions, file edits, output bytes, comparable token usage and approval requests separately. Keep raw traces private and report missing evidence.
- [x] #2 Require one monitored startup command with known inputs and access, two with a note needing review. Measure update plus re-arm separately against its agreed budget. Fail on avoidable status checks, implementation searches, generated helpers, ad hoc Python, unnecessary escalations or repeated verified steps.
- [x] #3 Verify both the supervisor and watcher, matching session, preserved delivery preferences and pending records. Demonstrate one subsequent delivery and one intake, then clean shutdown. Keep the existing session-guard and Claude acceptance checks strict.
- [x] #4 Test genuine access denial, a foreign owner and a pause separately from the clean path. Check no unapproved work, takeover or false readiness. Make the documented acceptance procedure reject the inefficient traces before accepting the corrected ones.
- [x] #5 Replay “Update SAMS, then re-arm SAMS watcher” with a stopped job and “Session is restarted, please re-arm SAMS watcher” with a surviving macOS login job. Use disposable folders, four pending requests, a recovery note with a work hold, a fixed preview preference and a no-note control.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The permanent trace checks reject hidden lookups, custom scripts, extra probes, lost state and wrong process pairs. Fresh MEDIUM and HIGH operators used one SAMS command for the clean cases and one extra command for an exact-token note review. Operator token counts were unavailable and remain unverified. Separate installed-client checks covered denial, subsequent delivery, intake and process shutdown.
<!-- SECTION:FINAL_SUMMARY:END -->
