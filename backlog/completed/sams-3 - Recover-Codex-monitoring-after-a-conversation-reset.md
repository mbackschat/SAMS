---
id: SAMS-3
title: Recover Codex monitoring after a conversation reset
status: Done
assignee: []
created_date: '2026-12-28T13:32:37Z'
updated_date: '2026-12-28T14:25:11Z'
field_updated_at:
  status: '2026-12-28T14:25:11.162Z'
  content: '2026-12-28T14:25:11.162Z'
labels: []
milestone: m-0
dependencies: []
references:
  - docs/FEEDBACK.md
  - scripts/codex_watch.py
priority: high
type: bug
ordinal: 3000
workflow_history:
  - at: '2026-12-28T13:32:37Z'
    author: Codex
    status: To Do
  - at: '2026-12-28T14:07:26Z'
    from: To Do
    status: In Progress
  - at: '2026-12-28T14:25:11Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M16. A new chat after /clear can see a live monitor owned by a different thread. No evidence proves termination of the old writer. Restage a thread change under a surviving parent, including arrivals during transfer.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 An ordinary join refuses a competing owner. The owner can explicitly retire a previous chat and request a scoped graceful handoff without identifying or killing a PID.
- [x] #2 Bind transfer to the live instance and selected participant. Refuse ambiguous, changed or unsupported owners and preserve pauses and unrelated conversations.
- [x] #3 Race and interrupt transfers. Reject stale checks, leave one verified replacement and recover pending and unread messages exactly once.
- [x] #4 Document the recovery prompt and limits for older monitors and verify the combined startup and upgrade paths.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Reproduce a surviving session guard with a new thread before designing handoff. Bind the repair to the selected device, exchange, role and generation. Require direct owner confirmation. Keep normal joins fail-closed and retain existing pause and upgrade checks.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
An explicit transfer allows the old guard to retire between deliveries. A changed note, target, folder or live instance invalidates the transfer. Rehearsals covered concurrent and interrupted transfers, queue-only preferences, restarted scanners under older supervisors, local transport replicas, a real thread change and recovery of pending and unread work. SAMS-5 tracks the separate queue warning after startup.
<!-- SECTION:FINAL_SUMMARY:END -->
