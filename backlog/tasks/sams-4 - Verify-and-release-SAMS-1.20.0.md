---
id: SAMS-4
title: Verify and release SAMS 1.20.0
status: To Do
assignee: []
created_date: '2026-12-28T13:32:37Z'
updated_date: '2026-12-28T14:19:56Z'
field_updated_at:
  content: '2026-12-28T14:19:56.280Z'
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
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Ship the three independent fixes together. Keep the verification evidence separate from the task summaries and respect the release and runtime approval boundaries.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Confirm SAMS-1, SAMS-2 and SAMS-3 are complete with independent reproductions and recovery evidence.
- [ ] #2 Check the combined candidate with the full suite, older folders, verified installation pins, startup, handoff and operational cost limits.
- [ ] #3 Record authorized runtime checks, their limits and hosted results against the candidate revision.
- [ ] #4 Verify the authorized branch, annotated version tag, release notes and installation from the published revision.
- [ ] #5 Resolve the reproduced CLI queue warning after handoff. Require two real guarded intake cycles, a no-intake case and separate evidence for desktop limits.
<!-- AC:END -->
