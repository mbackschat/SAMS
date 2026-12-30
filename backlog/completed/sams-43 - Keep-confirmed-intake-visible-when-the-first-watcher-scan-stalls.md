---
id: SAMS-43
title: Keep confirmed intake visible when the first watcher scan stalls
status: Done
assignee: []
created_date: '2026-12-30T19:47:43Z'
updated_date: '2026-12-30T20:15:33Z'
field_updated_at:
  status: '2026-12-30T20:15:33.250Z'
  content: '2026-12-30T20:15:33.250Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 7000
workflow_history:
  - at: '2026-12-30T19:47:43Z'
    status: To Do
  - at: '2026-12-30T19:47:58Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T20:15:33Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M109. A fresh Codex session can commit initial intake and then stall before its heartbeat. The supervisor kept the confirmed output buffered and exited without showing the pending work.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 After real intake and simulated heartbeat failure, print the confirmed result exactly once, refuse readiness and leave the work recoverable. Warn when startup failed before receiving intake evidence.
- [x] #2 Check ordinary startup, eligible replacement and macOS login supervision for redundant output, private logs, duplicate notices and errors.
- [x] #3 Inject a Claude waiter spawn failure after actual detector intake. Verify the stopped pair, original diagnostic and reconciliation guidance, no repeated intake and recoverable pending work.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M110. Claude detector intake can complete before the waiter launches. An exception while spawning the waiter returned no result and only the operating system error. Keep the error, surface complete confirmed intake if available, avoid readiness and make uncertain recovery explicit.

M115. Injected a detector termination timeout during lost verification. The timeout displaced the original failure and skipped waiter cleanup. Stop both newly launched children before either wait, bound the fallback, and check both handles plus their control pipes. The abort path does not act on a prior session.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
On an interrupted start both adapters now show completed intake if available, keep pending work and withhold monitoring readiness. Verified first-scan stalls, waiter launch failure, broken pipes, lost verification, process cleanup and real client lifecycle tests in isolated profiles.
<!-- SECTION:FINAL_SUMMARY:END -->
