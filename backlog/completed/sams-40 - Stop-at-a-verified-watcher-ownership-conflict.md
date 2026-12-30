---
id: SAMS-40
title: Stop at a verified watcher ownership conflict
status: Done
assignee: []
created_date: '2026-12-30T18:32:44Z'
updated_date: '2026-12-30T18:47:15Z'
field_updated_at:
  status: '2026-12-30T18:47:15.682Z'
  content: '2026-12-30T18:47:15.682Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 11000
workflow_history:
  - at: '2026-12-30T18:32:44Z'
    status: To Do
  - at: '2026-12-30T18:40:19Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T18:47:15Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M83. When a recovery note accompanied a different owner, Claude Code interpreted the handoff hint as a request to probe status, process ancestry and the runtime guide. No takeover occurred.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Explicitly report a different or unverifiable owner in the first refusal with no intake, probe or takeover. Keep a legitimate handoff available on owner confirmation.
- [x] #2 Cover the note and bare cases for Codex and Claude Code with disposable owners, including the response to an explicit handoff.
- [x] #3 Demonstrate the owner-conflict prompt against real installed CLIs and account for any remaining probes.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Refused an unverified owner before displaying a note or taking a message. The confirmed handoff retains the note check. Passed the session and handoff suite. Fresh signed-in Codex and Claude trials each stopped after one SAMS invocation with and without notes, preserving the original watcher and four pending requests.
<!-- SECTION:FINAL_SUMMARY:END -->
