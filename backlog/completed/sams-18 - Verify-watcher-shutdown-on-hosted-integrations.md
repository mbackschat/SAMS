---
id: SAMS-18
title: Verify watcher shutdown on hosted integrations
status: Done
assignee: []
created_date: '2026-12-29T19:44:43Z'
updated_date: '2026-12-29T20:13:06Z'
field_updated_at:
  status: '2026-12-29T20:13:06.398Z'
  content: '2026-12-29T20:13:06.398Z'
labels: []
dependencies: []
type: task
ordinal: 3000
workflow_history:
  - at: '2026-12-29T19:44:43Z'
    status: In Progress
  - at: '2026-12-29T20:13:06Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M37. Check lifetime of the remaining integration processes with disposable Linux jobs, distinguishing server and bridge lifetimes from a client window.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Run isolated Pi, OpenCode and T3 checks and verify watcher processes and lock release before cleanup.
- [x] #2 Keep the user guidance aligned with the actual owning process and state any test limits.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The hosted terminal and server checks verify Pi quit, interrupts and RPC disconnect, OpenCode shared and standalone lifetimes, and T3 bridge group shutdown before cleanup. Runtime guides identify the actual owners and scoped stop controls. Hosted evidence is in Actions run 52602888613.
<!-- SECTION:FINAL_SUMMARY:END -->
