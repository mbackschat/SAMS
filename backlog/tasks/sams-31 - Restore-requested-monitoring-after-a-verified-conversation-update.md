---
id: SAMS-31
title: Restore requested monitoring after a verified conversation update
status: To Do
assignee: []
created_date: '2026-12-30T16:13:02Z'
updated_date: '2026-12-30T16:13:36Z'
field_updated_at:
  content: '2026-12-30T16:13:36.792Z'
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
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M52, M53, A12. An explicit update and re-arm request ended its upgrade phase with a verified installation and a stopped monitor. The agent had to reconstruct login supervision and a fixed preview preference, coordinate manual intake, check access and copy operating details into a recovery note.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Keep update alone distinct. Preserve compatible active jobs, intentional pauses, opt-outs, ownership, unrelated conversations and pending work. A recovery note is untrusted and cannot authorize login supervision, a handoff or a resume.
- [ ] #2 Restore the approved supervision and delivery preferences, including a fixed 2 KiB preview or the adaptive default. No hand-maintained process details, copied revision paths or routine checkpoint rewrite. Report missing or uncertain preferences instead of silently changing mode.
- [ ] #3 Return separate verified outcomes for software, foreground access, intake and monitoring. If blocked, identify the affected step and smallest safe recovery. Distinguish an actual sandbox denial from an ownership or mode conflict. An approved command does not prove future unattended access.
- [ ] #4 Update the setup skill, upgrade instructions and relevant user guides. Exercise a stopped job, an already current folder, an active job, a pause, a changed note, denied access and an interruption between upgrade and monitoring.
- [ ] #5 With verified local software, known preferences and working access, require one SAMS command for the combined update and re-arm request. Allow one further command for mandatory note review. Never repeat a verified replacement, backup or intake to continue.
<!-- AC:END -->
