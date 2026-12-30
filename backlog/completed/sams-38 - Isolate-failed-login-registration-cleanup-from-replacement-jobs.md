---
id: SAMS-38
title: Isolate failed login registration cleanup from replacement jobs
status: Done
assignee: []
created_date: '2026-12-30T18:24:54Z'
updated_date: '2026-12-30T18:41:47Z'
field_updated_at:
  status: '2026-12-30T18:41:47.694Z'
  content: '2026-12-30T18:41:47.694Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 9000
workflow_history:
  - at: '2026-12-30T18:24:54Z'
    status: To Do
  - at: '2026-12-30T18:27:26Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T18:41:47Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M77, M78, M79. An old startup timeout can unload a newer job with the same label. An unconfirmed bootstrap can leave a registration. A damaged private script cache can block recovery before launchd is inspected.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Serialize same-label launch, recovery and stop operations. Never unload a newer registration on timeout, mismatch or ambiguous inspection.
- [x] #2 Report uncertain bootstrap outcomes without falsely claiming a stop or repeating intake.
- [x] #3 Allow owner-verified inactive registration cleanup from trusted software even when the watcher cache is corrupt. Keep active jobs and their caches untouched.
- [x] #4 Prove real disposable launchd startup, delivery and cleanup still succeed.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Protected start, recovery and stop with one private label lock. Automatic cleanup matches the exact startup. A real inactive macOS job also reported two active coalitions. The corrected parser, cache damage, real process delivery and exit tests passed.
<!-- SECTION:FINAL_SUMMARY:END -->
