---
id: SAMS-35
title: Accept a verified caller when adding participants
status: Done
assignee: []
created_date: '2026-12-30T18:07:35Z'
updated_date: '2026-12-30T18:26:37Z'
field_updated_at:
  status: '2026-12-30T18:26:37.259Z'
  content: '2026-12-30T18:26:37.259Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 6000
workflow_history:
  - at: '2026-12-30T18:07:35Z'
    status: To Do
  - at: '2026-12-30T18:07:43Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T18:26:37Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M71. A Codex operator used the same --self argument as other mailbox commands to add a participant. The extra parser error required a retry despite complete information.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Accept the existing add syntax and an optional existing participant as --self in the same command.
- [x] #2 Reject unknown, paused or wrong-replica identities before changing the roster. Preserve creator checks, caller records and history.
- [x] #3 Verify a fresh operator can add a participant without a help call, second attempt or redundant status lookup.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Accept optional --self on roster additions, retaining organizer syntax and creator-only replication. Verified with the corrected integrated run of 193 tests and fresh Codex and Claude Code operators. Both added one participant in one command without a lookup or retry.
<!-- SECTION:FINAL_SUMMARY:END -->
