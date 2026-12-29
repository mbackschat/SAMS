---
id: SAMS-21
title: Start and inspect an existing conversation with one agent command
status: Done
assignee: []
created_date: '2026-12-29T20:58:03Z'
updated_date: '2026-12-29T21:55:45Z'
field_updated_at:
  content: '2026-12-29T21:55:45.388Z'
  status: '2026-12-29T21:55:45.388Z'
labels: []
dependencies: []
ordinal: 2000
workflow_history:
  - at: '2026-12-29T20:58:03Z'
    status: In Progress
  - at: '2026-12-29T21:55:45Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M40. A status question and normal start took repeated probes, broad guide reads and post-launch checks.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Integrate access, identity, ownership, pause checks, bounded intake and verified monitoring or reuse.
- [x] #2 Test concurrent starts, pauses, failures, recovery, isolation, transports and supported runtime paths.
- [x] #3 Route known-folder prompts through compact skill and operation guides with no redundant reads.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M42, M43. A resume waiter raced the old pause and an interrupted launcher could leave a single child. Guard the managed pair with the session relay, one foreground acknowledgement and an interruption notice. Check the real plugin and the separate Background Bash fallback. Preserve busy roles, legacy handoff and explicit idle-only operation.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
One start command validates access, note and owner, recovers pending work, and verifies a new or reused monitor. Pause and resume preserve participant isolation. Disposable Codex and Claude sessions and local, Git and sync fixtures cover rollback, interruptions, fallback and restart.
<!-- SECTION:FINAL_SUMMARY:END -->
