---
id: SAMS-29
title: Re-arm an existing watcher without manual intake or extra probes
status: Done
assignee: []
created_date: '2026-12-30T16:12:41Z'
updated_date: '2026-12-30T16:46:07Z'
field_updated_at:
  status: '2026-12-30T16:46:07.468Z'
  content: '2026-12-30T16:46:07.468Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 1000
workflow_history:
  - at: '2026-12-30T16:12:41Z'
    status: To Do
  - at: '2026-12-30T16:35:57Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T16:46:07Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M48, M49. The macOS setup instructions led a returning agent to use --manual against its own running watcher. The diagnostic suggested verifying ownership, although the command requires a free slot. A status check and elevated retry could never satisfy that condition.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Route re-arm, including a surviving macOS login job, through the ordinary monitored command. Distinguish initial installation, manual intake and explicit resume in the CLI, setup skill and guides.
- [x] #2 With a known folder, participant and working access, require one SAMS command. A nonempty recovery note can require one more after review. Preserve holds and reject changed notes, suspended bindings, stale ownership and unapproved handoffs before intake.
- [x] #3 When --manual conflicts with a live watcher, report its state and ownership and give the safe next action in the same response. Never recommend additional privileges for a mode conflict or suggest taking over another session.
- [x] #4 Verify a matching watcher is reused with the same identity and delivery mode, with no duplicate job or repeated intake. Preserve outstanding work. Leave genuine manual intake available when stopped.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Reproduced manual conflict against a supervised scanner and the same process reused on normal startup. An unchanged free-text note still requires review before intake.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Monitored startup reuses the verified job and preserves pending work. A conflicting manual request now explains the occupied slot and only offers reuse for a matching owner. Session, setup, operations, permissions and guide tests include both paths and changed notes.
<!-- SECTION:FINAL_SUMMARY:END -->
