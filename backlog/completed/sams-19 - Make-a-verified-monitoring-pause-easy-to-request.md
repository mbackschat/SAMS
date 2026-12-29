---
id: SAMS-19
title: Make a verified monitoring pause easy to request
status: Done
assignee: []
created_date: '2026-12-29T20:17:28Z'
updated_date: '2026-12-29T20:29:09Z'
field_updated_at:
  status: '2026-12-29T20:29:09.831Z'
  content: '2026-12-29T20:29:09.831Z'
labels: []
dependencies: []
ordinal: 2000
workflow_history:
  - at: '2026-12-29T20:17:28Z'
    status: In Progress
  - at: '2026-12-29T20:29:09Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M38. Provide the same short prompt before closing or clearing a session. Explain how to prove a stop without touching other jobs or losing work.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 README and playbook put the exact user prompt beside exit and handoff guidance, with single-conversation scope and stopped-state verification.
- [x] #2 Agent guidance covers the applicable stop controls and persistent exceptions. Test the prompt, status check and existing size budgets.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The README and playbook give one pause prompt, show how to select a conversation and require job exit plus stopped status. A two-watcher test preserves unread work and the other participant. The quickstart and skill remain within their size limits.
<!-- SECTION:FINAL_SUMMARY:END -->
