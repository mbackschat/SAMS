---
id: SAMS-12
title: Use the current PATH for SAMS across agent runtimes
status: In Progress
assignee: []
created_date: '2026-12-28T22:46:28Z'
updated_date: '2026-12-28T23:48:43Z'
field_updated_at:
  status: '2026-12-28T23:13:12.229Z'
  content: '2026-12-28T23:48:43.491Z'
labels: []
dependencies: []
priority: high
type: feature
ordinal: 2000
workflow_history:
  - at: '2026-12-28T22:46:28Z'
    status: In Progress
  - at: '2026-12-28T22:51:59Z'
    from: In Progress
    status: To Do
  - at: '2026-12-28T23:13:12Z'
    from: To Do
    status: In Progress
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M21, M23. Require a supported python3 on PATH for all agents. Do not ship an interpreter or save machine-specific tool paths. Keep setup and recovery small across many conversations.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Record the portability rule and guard launches, hooks, adapters, notices and setup against absolute paths to Python or machine-specific executables.
- [ ] #2 Use the current process PATH for python3, including child launches. Check compatibility at startup and in doctor, with a clear remedy for missing or incompatible Python.
- [ ] #3 Verify different compatible minor versions, path changes, pinned conversations and a working shared-folder exchange without per-conversation dependencies.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
The owner requested the root cause analysis before implementation. Inspection found python3 lookups in setup, Claude relay and notices, Pi and OpenCode launches and upgrades, T3 notices and manual commands. A self-contained runtime with the present protocol is the first option to verify. Any new operating system builds must preserve local script pins and avoid changing the host project interpreter.

The owner rejected a bundled runtime, including one shared installation. Keep the existing Python 3.9+ requirement, use python3 by name and share optional dependencies outside conversations. The earlier evaluation is superseded.

M24. Search paths belong to the running process. Re-resolve the python3 name across in-place upgrades on Linux and macOS. Recover from an owner-requested shell profile change without restarting the agent or evaluating a profile on a delivery.
<!-- SECTION:NOTES:END -->
