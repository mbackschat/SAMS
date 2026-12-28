---
id: SAMS-4
title: Verify and release SAMS 1.20.0
status: In Progress
assignee: []
created_date: '2026-12-28T13:32:37Z'
updated_date: '2026-12-28T14:43:37Z'
field_updated_at:
  status: '2026-12-28T14:35:33.003Z'
  content: '2026-12-28T14:43:37.002Z'
labels: []
milestone: m-0
dependencies:
  - SAMS-1
  - SAMS-2
  - SAMS-3
  - SAMS-5
references:
  - docs/ACCEPTANCE.md
priority: high
type: task
ordinal: 4000
workflow_history:
  - at: '2026-12-28T13:32:37Z'
    author: Codex
    status: To Do
  - at: '2026-12-28T14:35:33Z'
    from: To Do
    status: In Progress
    checked: {ac: [1, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Ship the three independent fixes together. Keep the verification evidence separate from the task summaries and respect the release and runtime approval boundaries.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Confirm SAMS-1, SAMS-2 and SAMS-3 are complete with independent reproductions and recovery evidence.
- [ ] #2 Check the combined candidate with the full suite, older folders, verified installation pins, startup, handoff and operational cost limits.
- [ ] #3 Record authorized runtime checks, their limits and hosted results against the candidate revision.
- [ ] #4 Verify the authorized branch, annotated version tag, release notes and installation from the published revision.
- [x] #5 Resolve the reproduced CLI queue warning after handoff. Require two real guarded intake cycles, a no-intake case and separate evidence for desktop limits.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Verified separate denied-write, pending and later delegation, and live-owner handoff cases. Blind invitation tests covered missing and granted authority, changed senders, unrelated edits and pauses. A real Codex workspace sandbox ran two guarded replies with a local model simulator. The original approval service timeout and desktop client remain outside this evidence. Next verify the combined candidate, upgrades, isolated clients and hosted checks.

A literal interactive Codex /clear left the original supervised watcher alive. Verified a cooperative transfer and two subsequent guarded checks and same-thread replies with the same replacement guard. A fresh scoped launch granted access only to the intended folder and kept its sibling unwritable. Verified interrupted and simultaneous upgrades from 1.18 and 1.19 and manual software replacement from 1.8 using disposable records.
<!-- SECTION:NOTES:END -->
