---
id: SAMS-2
title: Carry owner-approved work and reply scope in one invitation
status: Done
assignee: []
created_date: '2026-12-28T13:32:37Z'
updated_date: '2026-12-28T14:06:56Z'
field_updated_at:
  status: '2026-12-28T14:06:56.973Z'
  content: '2026-12-28T14:06:56.973Z'
labels: []
milestone: m-0
dependencies: []
references:
  - docs/FEEDBACK.md
  - docs/COMMUNICATION.md
priority: high
type: feature
ordinal: 2000
workflow_history:
  - at: '2026-12-28T13:32:37Z'
    author: Codex
    status: To Do
  - at: '2026-12-28T13:48:09Z'
    from: To Do
    status: In Progress
  - at: '2026-12-28T14:06:56Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
R14, R15 and S17. One reviewer received a request after joining and another found work already waiting. An invitation limited to joining gave neither reviewer a task. Offer an owner-approved brief once so a permitted review and reply can finish unattended.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Exercise both arrival orders with a named counterpart, defined work, permitted reply, pending requests and future requests.
- [x] #2 A directly approved brief suffices without another routine authorization question. Retain the monitoring-only option and compatibility with older invitations.
- [x] #3 Templates, roster entries, inbox text and saved state cannot expand authority. Test wrong sender, out-of-scope work, paused monitoring and unrelated conversations.
- [x] #4 Update the skill, fallback and short prompts. Measure the confirmed setup and routine reply budgets.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Test creator output, a first join with waiting work and a later arrival. Keep approval in the human-relayed invitation only. Preserve the setup and routine call budgets.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
A confirmed brief travels only in the matching owner-pasted invitation. Independent synthetic agent decisions covered join, later arrival, monitor-only, changed sender, out-of-scope work, other folders and pause. Filesystem exercises verified separate threaded replies and bounded setup and routine work. Delivery and agent decisions were tested separately.
<!-- SECTION:FINAL_SUMMARY:END -->
