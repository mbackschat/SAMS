---
id: SAMS-57
title: Distinguish joining from automatic monitoring in setup guidance
status: Done
assignee: []
created_date: '2027-01-01T17:59:17Z'
updated_date: '2027-01-01T18:00:37Z'
field_updated_at:
  status: '2027-01-01T18:00:37.300Z'
  content: '2027-01-01T18:00:37.301Z'
labels: []
dependencies: []
priority: low
type: docs
ordinal: 1000
workflow_history:
  - at: '2027-01-01T17:59:17Z'
    status: To Do
  - at: '2027-01-01T17:59:24Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T18:00:37Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M155. The README says a bare invitation starts monitoring for all agents and assumes the creator can verify a watcher in every setup. Manual runtimes report MONITOR_REQUIRED.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Describe monitoring defaults and the manual fallback at the point where invitations are shared.
- [x] #2 Verify that the README still separates authorization for work and replies from joining and matches the runtime setup guide.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The README identifies the default Codex and Claude Code monitors, offers notifications or manual checks for other runtimes and keeps existing permissions separate. The invitation check failed on the original claim and passed with the correction.
<!-- SECTION:FINAL_SUMMARY:END -->
