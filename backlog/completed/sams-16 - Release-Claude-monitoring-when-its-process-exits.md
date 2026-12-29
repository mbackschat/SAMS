---
id: SAMS-16
title: Release Claude monitoring when its process exits
status: Done
assignee: []
created_date: '2026-12-29T19:44:43Z'
updated_date: '2026-12-29T20:18:40Z'
field_updated_at:
  status: '2026-12-29T20:18:40.631Z'
  content: '2026-12-29T20:18:40.631Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 1000
workflow_history:
  - at: '2026-12-29T19:44:43Z'
    status: In Progress
  - at: '2026-12-29T20:18:40Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M34 and M35. A Claude exit can leave a Bash or zsh wrapper running after Claude itself disappears. Verify shutdown without relying on fixture cleanup.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Exercise /exit, confirmed Ctrl-C and /clear in an installed Claude CLI with an isolated model. Identify wrappers, detector, waiter and relay before and after each transition.
- [x] #2 An abrupt CLI loss releases relay, detector, fallback waiter, shell wrappers and watcher locks without requiring a message.
- [x] #3 Verify that ending one session preserves unrelated sessions and unread work and document the background choice.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The relay and monitoring jobs check the Claude process while idle even if a shell survives. Reproduced the orphan with an isolated CLI and independent owner tests. Verified exit confirmation, interrupts, fallback ownership on clear, relay cleanup, loss during offline backoff, unread recovery and a second active session.
<!-- SECTION:FINAL_SUMMARY:END -->
