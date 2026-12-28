---
id: SAMS-3
title: Recover Codex monitoring after a conversation reset
status: To Do
assignee: []
created_date: '2026-12-28T13:32:37Z'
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
    status: To Do
    author: Codex
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M16. A new chat after /clear can see a live monitor owned by a different thread. No evidence proves termination of the old writer. Restage a thread change under a surviving parent, including arrivals during transfer.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 An ordinary join refuses a competing owner. The owner can explicitly retire a previous chat and request a scoped graceful handoff without identifying or killing a PID.
- [ ] #2 Bind transfer to the live instance and selected participant. Refuse ambiguous, changed or unsupported owners and preserve pauses and unrelated conversations.
- [ ] #3 Race and interrupt transfers. Reject stale checks, leave one verified replacement and recover pending and unread messages exactly once.
- [ ] #4 Document the recovery prompt and limits for older monitors and verify the combined startup and upgrade paths.
<!-- AC:END -->
