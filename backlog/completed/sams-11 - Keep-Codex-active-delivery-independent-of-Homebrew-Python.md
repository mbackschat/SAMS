---
id: SAMS-11
title: Keep Codex active delivery independent of Homebrew Python
status: Done
assignee: []
created_date: '2026-12-28T22:40:49Z'
updated_date: '2026-12-29T00:28:43Z'
field_updated_at:
  content: '2026-12-29T00:28:43.342Z'
  status: '2026-12-29T00:28:43.342Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 1000
workflow_history:
  - at: '2026-12-28T22:40:49Z'
    status: In Progress
  - at: '2026-12-29T00:28:43Z'
    checked: {ac: [1, 2, 3, 4, 5]}
  - at: '2026-12-29T00:28:43Z'
    from: In Progress
    status: Done
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M19, M20, M22, M23. A broken private Python link left a verified Codex watcher on the idle queue. Use python3 on the current PATH and check the actual WebSocket capability.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Use python3 from PATH for setup, sessions, standalone watchers, doctor and macOS supervision. Honor explicit queue-only choices.
- [x] #2 Require a callable websockets.sync.client.unix_connect and distinguish idle-only delivery from active capability in diagnostics, status and guidance.
- [x] #3 Test missing, broken and incompatible interpreters, PATH changes and a working dependency. Preserve single submission and reject unverified targets.
- [x] #4 Document a version-independent setup and verify busy and idle delivery through an isolated Codex CLI.
- [x] #5 M22. Handle a lost interpreter after startup without dropping the pending arrival or retrying any possibly submitted notice.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
A controlled CLI comparison with a simulated model reproduced an extra turn on the broken link. Restoring the managed runtime delivered during the original turn with an empty queue, then woke the idle thread once. A post-start link loss stopped the guard before submission. The initial import probe also accepted a non-callable symbol. The specific removal operation is unconfirmed. Keep explicit opt-outs and test both failure timings.

PATH now replaces the earlier interpreter override proposal. Shared dependencies must work without installing Python in any conversation or assuming a specific package manager.

M27. Verify startup without a client followed by recovery, loss after startup, a stale ambient package alongside a usable SAMS library, isolated per-user installation consent, and explicit queue-only preference. Never retry a possibly submitted notification.

M29 and M30. Both readiness paths now use the latest notice evidence. The standalone idle-only hook also waits briefly for python3 when no process started. Installed Codex with a local simulator delivered five notices in a busy turn and the next idle notice after removal of the prior executable and library search path. Confirmed explicit opt-out, failed probe classification, automatic repair, first-scan backlog, temporary and permanent loss before submission, and no retry on uncertain receipt.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Resolve python3 at each launch. Independently validate the client, thread and delivery stage, including idle-only fallback.
<!-- SECTION:FINAL_SUMMARY:END -->
