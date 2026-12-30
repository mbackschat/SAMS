---
id: SAMS-41
title: Verify a moved synced folder in the approved rebind command
status: Done
assignee: []
created_date: '2026-12-30T19:18:29Z'
updated_date: '2026-12-30T19:28:27Z'
field_updated_at:
  status: '2026-12-30T19:28:27.644Z'
  content: '2026-12-30T19:28:27.644Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 6000
workflow_history:
  - at: '2026-12-30T19:18:29Z'
    status: To Do
  - at: '2026-12-30T19:18:41Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T19:28:27Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M99. A Claude trial read three guides and launched follow-up diagnostics after a verified move. The sync guide explicitly requested doctor and audit. Make the move itself confirm access and records without repeating the full scan, preserving the owner confirmation boundary.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Verify all local and transport evidence needed by rebind with no import, send, silent repair or duplicate payload scan. Preserve read-only planning and stop on failed checks.
- [x] #2 After --apply, verify installed configuration and demonstrate correct output if verification fails after replacement. Keep warnings actionable and invitations, unrelated roles and history untouched.
- [x] #3 Test a successful, denied and interrupted move. Direct the agent to stop after verified success without follow-up commands. Update the quick route and sync guide.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Rebind checks local writes, material, membership, payloads and transport history once, then verifies the saved target under lock. A failed readback keeps success unconfirmed. Updated both guides. Move, audit and doctor checks passed. SAMS-33 separately counts live operator choices including redundant help attempts.
<!-- SECTION:FINAL_SUMMARY:END -->
