---
id: SAMS-5
title: Investigate a Codex desktop wake followed by a stopped watcher
status: In Progress
assignee: []
created_date: '2026-12-28T13:32:38Z'
updated_date: '2026-12-28T14:19:55Z'
field_updated_at:
  status: '2026-12-28T14:19:55.823Z'
  content: '2026-12-28T14:19:55.823Z'
labels: []
milestone: m-0
dependencies: []
references:
  - https://github.com/mbackschat/SAMS/issues/2
priority: high
type: bug
ordinal: 5000
workflow_history:
  - at: '2026-12-28T13:32:38Z'
    author: Codex
    status: To Do
  - at: '2026-12-28T14:19:55Z'
    from: To Do
    status: In Progress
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

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M18. Reproduced the exact queue warning and stopped watcher in a separate Codex CLI workspace-write thread after a verified handoff, with and without a managed terminal. The notice reached the disposable thread. Its guard was already stale. This blocks unattended recovery in the CLI too. Capture the raw queue result, exercise more than one real delivery and test loss of intake without retransmission. Keep desktop verification distinct.
<!-- SECTION:NOTES:END -->
