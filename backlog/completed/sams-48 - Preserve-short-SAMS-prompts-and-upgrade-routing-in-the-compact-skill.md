---
id: SAMS-48
title: Preserve short SAMS prompts and upgrade routing in the compact skill
status: Done
assignee: []
created_date: '2027-01-01T00:50:09Z'
updated_date: '2027-01-01T01:03:59Z'
field_updated_at:
  status: '2027-01-01T01:03:59.466Z'
  content: '2027-01-01T01:03:59.466Z'
labels: []
milestone: m-2
dependencies: []
priority: high
type: bug
ordinal: 1000
workflow_history:
  - at: '2027-01-01T00:50:09Z'
    status: To Do
  - at: '2027-01-01T00:50:16Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T01:03:59Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M138. Fitting the batch examples into the setup skill lost explicit setup, pause and upgrade triggers, plus the names of gated upgrade responses.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Enforce existing short activation phrases and named upgrade recovery steps while preserving all safety guidance.
- [x] #2 Keep both the raw and line-numbered guidance within 4 KiB, with the setup skill under 401 words.
- [x] #3 Verify that both signed-in CLIs still handle already reviewed decisions with a single SAMS command in synthetic conversations.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Restored activation, discovery and upgrade instructions inside the existing source and rendered limits. Both signed-in clients handled reviewed decisions with one mark. The plain Codex turn loaded two guides and the conflict turn listed a directory before reading the guide. Both still fail the strict effort gate. The optional project rule prevented that scan in a separate trial. Preserve the interrupted attempt separately.
<!-- SECTION:FINAL_SUMMARY:END -->
