---
id: SAMS-5
title: Investigate a Codex desktop wake followed by a stopped watcher
status: To Do
assignee: []
created_date: '2026-12-28T13:32:38Z'
labels: []
dependencies: []
references:
  - https://github.com/mbackschat/SAMS/issues/2
priority: medium
type: bug
ordinal: 5000
workflow_history:
  - at: '2026-12-28T13:32:38Z'
    status: To Do
    author: Codex
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M17. Public report of one queue-only desktop notification that reached the agent despite a resume warning. The watcher exited before guarded intake. The queue exit code is unknown. This is separate from denied writes, delegation and /clear.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Restage an ambiguous queued result with and without subsequent verified intake. Distinguish the adapter outcome from the queue exit code.
- [ ] #2 Establish a safe recovery rule without suppressing unrelated warnings, advancing intake on submission or sending duplicate notices. Document the evidence and supported limits.
<!-- AC:END -->
