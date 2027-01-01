---
id: SAMS-52
title: Reuse the SAMS skill when the client has already loaded it
status: Done
assignee: []
created_date: '2027-01-01T13:08:54Z'
updated_date: '2027-01-01T13:13:15Z'
field_updated_at:
  status: '2027-01-01T13:13:15.228Z'
  content: '2027-01-01T13:13:15.228Z'
labels: []
milestone: m-2
dependencies: []
priority: medium
type: bug
ordinal: 1000
workflow_history:
  - at: '2027-01-01T13:08:54Z'
    status: To Do
  - at: '2027-01-01T13:09:05Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T13:13:15Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M149. A shortcut trial read the guide before the one correct SAMS command. Inspect the model input independently in disposable profiles and distinguish an injected guide from a separate agent read.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Verify that Codex injects exactly one complete guide from the plugin and portable link. Keep shortcut traces strict about rereads.
- [x] #2 Guide the agent to use an already loaded skill. Verify a fresh synthetic shortcut turn, report project reads separately and keep the original attempt.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Kept both shortcut names unchanged and made guide use single-pass. Verified full injection with an installed Codex CLI against a local simulator. Signed-in shortcut trials on both clients performed one SAMS command for batch, named inbox and permissions with correct records. The additional Codex project checks in two turns still fail the strict tool budget.
<!-- SECTION:FINAL_SUMMARY:END -->
