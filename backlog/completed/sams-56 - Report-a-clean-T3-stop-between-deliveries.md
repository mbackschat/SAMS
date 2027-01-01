---
id: SAMS-56
title: Report a clean T3 stop between deliveries
status: Done
assignee: []
created_date: '2027-01-01T17:34:32Z'
updated_date: '2027-01-01T17:36:20Z'
field_updated_at:
  status: '2027-01-01T17:36:20.614Z'
  content: '2027-01-01T17:36:20.615Z'
labels: []
dependencies: []
priority: medium
type: bug
ordinal: 1000
workflow_history:
  - at: '2027-01-01T17:34:32Z'
    status: To Do
  - at: '2027-01-01T17:34:37Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T17:36:20Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M154. The hosted quiet-stop check saw exit code 1 immediately after Ready. Distinguish an intentional idle stop from an interruption before startup or during an unconfirmed notification.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A stop as Ready or an acknowledged delivery is printed exits cleanly and releases the watcher.
- [x] #2 Interrupted startup and unconfirmed delivery still report uncertainty without automatic retries.
- [x] #3 Reproduce the timing deterministically with a disposable peer and check normal handoff, receipt and error handling.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The T3 bridge treats a stop as clean after readiness until delivery starts and again once the watcher acknowledgement is written. Deterministic signal tests reproduced the error at Ready and queued and verified watcher release. Startup and unconfirmed sends still fail visibly. The original hosted log recorded the exit code without the exact signal location.
<!-- SECTION:FINAL_SUMMARY:END -->
