---
id: SAMS-45
title: Complete selected pending messages and report counts in one call
status: Done
assignee: []
created_date: '2026-12-31T23:56:38Z'
updated_date: '2027-01-01T00:32:02Z'
field_updated_at:
  status: '2027-01-01T00:32:02.242Z'
  content: '2027-01-01T00:32:02.242Z'
labels: []
milestone: m-2
dependencies: []
priority: high
type: feature
ordinal: 2000
workflow_history:
  - at: '2026-12-31T23:56:38Z'
    status: To Do
  - at: '2027-01-01T00:04:53Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T00:32:02Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M129, M130. An agent spent three calls on three marks plus another for counts. Repeated ID arguments can silently select the last ID. Reduce both tool calls and repeated disk work.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Accept one or distinct notes for explicitly selected pending IDs, with one result and pending and blocked counts, without changing ordinary single-ID output.
- [x] #2 Validate the entire selection under one participant lock, preserve other messages and final replies, and recover incomplete writes without duplicates or rewriting receipt history.
- [x] #3 Verify effort and the final records on synthetic success and failure turns for Codex and Claude. Update the skill, quickstart and operator guides within their limits.
- [x] #4 Accept an inline batch or an existing file without creating helper files. Give line-specific diagnostics and runnable help. Exclude sending and cancellation from bulk changes.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M133. Prefer one inline standard input stream over a new file. Support redirection from an already reviewed file. Use explicit message IDs, status and optional note with bounded input and actionable line and field errors. The owner approved short signed-in synthetic trials for both installed CLIs.

M134, M135. Initial signed-in trials preserved. Codex selected grouped marks but ran one or two redundant inbox checks. Claude used one shared mark, chose a pending lookup for a blocked selection and was denied the heredoc in its restricted test profile. Keep those permissions. Support the same literal JSON rows as command operands, clarify direct conditional marking and retest unchanged prompts. A rejected or redundant action is not a pass.

M136, M137. A valid repeated-ID variant exposed a comparison gap. Preserve ID order and reject omissions and duplicates. Reject a partly stale selection even for a matching prior result. Only unchanged batches can confirm nonpending results.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Batch decisions now check the selected payloads before a single recoverable change. Verified grouped IDs, per-message objects, file input, concurrent and interrupted writes, and replica compatibility. Both signed-in clients chose one mark on the revised synthetic workflows, including a refusal. Retained the original failures and independently rechecked the repeated-ID trace. Rule-only clients also selected one command. See the workflow acceptance guide for reproduction.
<!-- SECTION:FINAL_SUMMARY:END -->
