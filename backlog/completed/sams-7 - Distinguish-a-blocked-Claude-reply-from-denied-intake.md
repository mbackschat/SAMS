---
id: SAMS-7
title: Distinguish a blocked Claude reply from denied intake
status: Done
assignee: []
created_date: '2026-12-28T14:48:22Z'
updated_date: '2026-12-28T14:50:38Z'
field_updated_at:
  status: '2026-12-28T14:50:38.930Z'
  content: '2026-12-28T14:50:38.930Z'
labels: []
milestone: m-0
dependencies: []
priority: high
ordinal: 5000
workflow_history:
  - at: '2026-12-28T14:48:22Z'
    status: In Progress
  - at: '2026-12-28T14:50:38Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A11. Claude Code ran intake but denied the reply command when a disposable profile only allowed the entire shell pipeline. Document the command boundary so an operator does not repeat completed work or broaden shell access.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 In a disposable client prove a denied reply leaves the original request pending and delivers nothing, then finish the same request exactly once with the approved command.
- [x] #2 Explain how to check the blocked command and preserve scope. Retain the two-call success budget and reject denied traces.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Verified pending state, no delivery after denial and one confirmed reply on scoped recovery in a disposable Claude client. The successful intake and reply still take two tools. Both trace checkers now explain the approval failure or a Codex diagnostic without dumping private tool input. The Claude guide covers the affected pipeline and how to resume safely.
<!-- SECTION:FINAL_SUMMARY:END -->
