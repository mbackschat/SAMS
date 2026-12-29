---
id: SAMS-17
title: Verify Codex session boundaries and watcher lifetime
status: Done
assignee: []
created_date: '2026-12-29T19:44:43Z'
updated_date: '2026-12-29T20:17:28Z'
field_updated_at:
  status: '2026-12-29T20:17:28.121Z'
  content: '2026-12-29T20:17:28.121Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 2000
workflow_history:
  - at: '2026-12-29T19:44:43Z'
    status: In Progress
  - at: '2026-12-29T20:17:28Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M36. A daemon can own background terminals after the interactive CLI disconnects. Check both the watcher and guard without disrupting another live thread or an explicitly persistent login job.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Prove process and lock outcomes for /exit, Ctrl-C and /clear with the installed client and a disposable shared server, including a no-daemon control.
- [x] #2 Exercise the shutdown path before server teardown, verify unread work remains available and another session remains independent.
- [x] #3 Document what terminates the job and how to verify it without signaling other sessions.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Real interactive Codex checks with an isolated model cover exit, idle Ctrl-C, clear, a second active client and the embedded-server control. The new chat identified the old owner before release. The watcher, session guard and shell exited before teardown, and offline intake stayed available. Documented thread unload and the distinct login job.
<!-- SECTION:FINAL_SUMMARY:END -->
