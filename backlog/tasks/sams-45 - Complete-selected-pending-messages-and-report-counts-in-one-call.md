---
id: SAMS-45
title: Complete selected pending messages and report counts in one call
status: To Do
assignee: []
created_date: '2026-12-31T23:56:38Z'
labels: []
milestone: m-2
dependencies: []
priority: high
type: feature
ordinal: 2000
workflow_history:
  - at: '2026-12-31T23:56:38Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M129, M130. An agent spent three calls on three marks plus another for counts. Repeated ID arguments can silently select the last ID. Reduce both tool calls and repeated disk work.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Accept one or distinct notes for explicitly selected pending IDs, with one result and pending and blocked counts, without changing ordinary single-ID output.
- [ ] #2 Validate the entire selection under one participant lock, preserve other messages and final replies, and recover incomplete writes without duplicates or rewriting receipt history.
- [ ] #3 Verify effort and the final records on synthetic success and failure turns for Codex and Claude. Update the skill, quickstart and operator guides within their limits.
<!-- AC:END -->
