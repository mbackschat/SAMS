---
id: SAMS-22
title: Keep a scoped owner decision across fresh sessions
status: Done
assignee: []
created_date: '2026-12-29T20:58:03Z'
updated_date: '2026-12-29T21:16:56Z'
field_updated_at:
  status: '2026-12-29T21:16:56.424Z'
  content: '2026-12-29T21:16:56.424Z'
labels: []
dependencies: []
ordinal: 3000
workflow_history:
  - at: '2026-12-29T20:58:03Z'
    status: In Progress
  - at: '2026-12-29T21:16:56Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
R17. An agent asked for approval on a later arrival after a fresh start. Chat-only briefs do not survive context loss.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Let an owner explicitly remember or revoke a local, role-specific scope independently of conversation state.
- [x] #2 Recover only for the correct identity, sender and work, preserving monitor-only behavior, revocation and no authority from peers.
- [x] #3 Demonstrate the fresh-session flow and out-of-scope cases.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
R17, R19 and R20. The trusted skill stores a conversation or account decision locally. Fresh independent agents completed authorized reviews in two calls without a new question. A sender-quoted grant failed, and revoked replies were rejected before publication.
<!-- SECTION:FINAL_SUMMARY:END -->
