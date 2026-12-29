---
id: SAMS-11
title: Keep Codex active delivery independent of Homebrew Python
status: In Progress
assignee: []
created_date: '2026-12-28T22:40:49Z'
updated_date: '2026-12-28T23:48:43Z'
field_updated_at:
  content: '2026-12-28T23:48:43.422Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 1000
workflow_history:
  - at: '2026-12-28T22:40:49Z'
    status: In Progress
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M19, M20, M22, M23. A broken private Python link left a verified Codex watcher on the idle queue. Use python3 on the current PATH and check the actual WebSocket capability.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Use python3 from PATH for setup, sessions, standalone watchers, doctor and macOS supervision. Honor explicit queue-only choices.
- [ ] #2 Require a callable websockets.sync.client.unix_connect and distinguish idle-only delivery from active capability in diagnostics, status and guidance.
- [ ] #3 Test missing, broken and incompatible interpreters, PATH changes and a working dependency. Preserve single submission and reject unverified targets.
- [ ] #4 Document a version-independent setup and verify busy and idle delivery through an isolated Codex CLI.
- [ ] #5 M22. Handle a lost interpreter after startup without dropping the pending arrival or retrying any possibly submitted notice.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
A controlled CLI comparison with a simulated model reproduced an extra turn on the broken link. Restoring the managed runtime delivered during the original turn with an empty queue, then woke the idle thread once. A post-start link loss stopped the guard before submission. The initial import probe also accepted a non-callable symbol. The specific removal operation is unconfirmed. Keep explicit opt-outs and test both failure timings.

PATH now replaces the earlier interpreter override proposal. Shared dependencies must work without installing Python in any conversation or assuming a specific package manager.

M27. Verify startup without a client followed by recovery, loss after startup, a stale ambient package alongside a usable SAMS library, isolated per-user installation consent, and explicit queue-only preference. Never retry a possibly submitted notification.
<!-- SECTION:NOTES:END -->
