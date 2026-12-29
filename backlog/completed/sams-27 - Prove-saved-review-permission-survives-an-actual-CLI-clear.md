---
id: SAMS-27
title: Prove saved review permission survives an actual CLI clear
status: Done
assignee: []
created_date: '2026-12-29T22:09:39Z'
updated_date: '2026-12-29T22:28:35Z'
field_updated_at:
  content: '2026-12-29T22:28:35.149Z'
  status: '2026-12-29T22:28:35.149Z'
labels: []
dependencies: []
type: task
ordinal: 1000
workflow_history:
  - at: '2026-12-29T22:09:39Z'
    status: In Progress
  - at: '2026-12-29T22:28:35Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
R22. New synthetic agents can validate decisions after a context change, but only the installed clients can show what /clear really does to the permit and watcher.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Save permission in an isolated profile, clear the actual client, recover a new request and match its saved scope.
- [x] #2 Verify that old watchers release, a new owner is verified and the disposable profile is cleaned up.
- [x] #3 Retain the distinction between scripted runtime evidence and independent model decisions.
- [x] #4 On a matching Claude session change release every old watch, bind the relay only to the new host event, and require fresh explicit startup. No automatic intake or activity in the old context.
- [x] #5 Observe Claude exit only once per terminal wait step and prove normal exits release the entire watcher pair and relay before teardown.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M45. A real Claude /clear released the old detector and waiter. In a disposable profile the next skill invocation did not start a relay again. The same CLI process emitted matching SessionEnd and SessionStart events with distinct session IDs and kept the plugin process alive when it did not voluntarily exit. Require a fresh binding, never reuse the old session or its jobs.

M46. Two installed Claude runs reported a clean exit as a failure. The harness called poll twice in one iteration and could fail after the process exited between calls. Cover that transition deterministically before repeating the installed-client checks.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Real Codex and Claude terminals in isolated profiles recovered the permit and pending review after a clear. Codex exposed both skills before and after the reset. Claude also recovered after interactive resume and received a subsequent idle arrival. The relay waits for the next socket before acknowledging a session change. Shutdown checks verify the captured process IDs before cleanup. Separate independent agents exercised review decisions.
<!-- SECTION:FINAL_SUMMARY:END -->
