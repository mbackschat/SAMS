---
id: SAMS-31
title: Restore requested monitoring after a verified conversation update
status: Done
assignee: []
created_date: '2026-12-30T16:13:02Z'
updated_date: '2026-12-30T17:30:38Z'
field_updated_at:
  status: '2026-12-30T17:30:38.195Z'
  content: '2026-12-30T17:30:38.195Z'
labels: []
milestone: m-1
dependencies:
  - SAMS-29
  - SAMS-30
priority: high
type: enhancement
ordinal: 3000
workflow_history:
  - at: '2026-12-30T16:13:02Z'
    status: To Do
  - at: '2026-12-30T17:08:12Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T17:30:38Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M52, M53, A12. An explicit update and re-arm request ended its upgrade phase with a verified installation and a stopped monitor. The agent had to reconstruct login supervision and a fixed preview preference, coordinate manual intake, check access and copy operating details into a recovery note.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Keep update alone distinct. Preserve compatible active jobs, intentional pauses, opt-outs, ownership, unrelated conversations and pending work. A recovery note is untrusted and cannot authorize login supervision, a handoff or a resume.
- [x] #2 Restore the approved supervision and delivery preferences, including a fixed 2 KiB preview or the adaptive default. No hand-maintained process details, copied revision paths or routine checkpoint rewrite. Report missing or uncertain preferences instead of silently changing mode.
- [x] #3 Return separate verified outcomes for software, foreground access, intake and monitoring. If blocked, identify the affected step and smallest safe recovery. Distinguish an actual sandbox denial from an ownership or mode conflict. An approved command does not prove future unattended access.
- [x] #4 Update the setup skill, upgrade instructions and relevant user guides. Exercise a stopped job, an already current folder, an active job, a pause, a changed note, denied access and an interruption between upgrade and monitoring.
- [x] #5 With verified local software, known preferences and working access, require one SAMS command for the combined update and re-arm request. Allow one further command for mandatory note review. Never repeat a verified replacement, backup or intake to continue.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M61–M65. The review found a pause race before ticket creation, lost confirmation on partial intake, refresh overwriting newer settings, explicit re-arm rejecting a compatible resident revision, and incomplete isolation between installation and restart. Reproduce each at the update boundary. Include explicit idle-only sessions, the actual controller profile and a second restart after an active update.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Explicit update plus re-arm verifies the installation, foreground access, intake and the owning session in one request. A reviewed note can add one retry without another replacement. Verified active and stopped jobs with isolated Codex and Claude clients, macOS login restarts and delivered notices. Covered concurrent pauses, interruption, denied writes, changed settings, switched folders and stale bytecode.
<!-- SECTION:FINAL_SUMMARY:END -->
