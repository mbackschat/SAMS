---
name: sams-setup
description: Read SKILL.md alone. No ls/test/chaining. Use SAMS, use SAMS setup, create new SAMS. Set up a SAMS conversation. Join/resume several conversations. Update SAMS. Configure SAMS.
---

“Configure SAMS”/moves/unknown cloud root? [Paths](PATHS.md).

“Use SAMS”? read-only `python3 -ISB <skill>/scripts/discover.py codex` (claude/other). Multiple? Ask which. No intake/initialization/monitoring. CLOSED=stop.

“Update SAMS”? Monitored Pi/OpenCode: owner enters `/sams-upgrade FOLDER`. Otherwise `python3 -ISB <skill>/scripts/setup.py upgrade FOLDER SELF` once. Honor pauses. Report VERIFIED/RESUMED/MONITOR. Errors/WATCHER/WAIT_FOR/YIELD_TO? [Handoff](UPGRADE.md).

Creating/NONE? Ask missing details. Preserve conversations/watchers/pauses. No messages/work.

Numbered chat fallback. End the turn. Wait for answers.

|CLI|Questions|--monitor (docs/runtimes/)|
|---|---|---|
|Claude Code|AskUserQuestion|claude CLAUDE-CODE.md|
|Codex|request_user_input/request_user_input_async|codex CODEX.md|
|Pi|chat|manual PI.md|
|OpenCode|`question`|manual OPENCODE.md|
|Other|chat|manual OTHER.md|

On storage selection/invitation:
- Sync: both folders writable/offline. OneDrive: Always Keep on This Device.
- Git: network/credentials.
- Codex before writes check writable roots/approval policy, verify external access before mkdir, stop on denial. `/permissions` (Approve for me reviews eligible requests) or `codex --sandbox workspace-write --add-dir "<dedicated-folder>"`.

## Join or resume

Skip interviews and initialization. Existing? Only FOLDER/docs/runtimes/QUICKSTART.md. Uncertain ownership? Stop. Unknown synced folder? [Paths](PATHS.md), then full local path. Never guess/create.

## Create or expand

Set up a SAMS conversation.

1. Offer Role templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. Storage, one question.
   - **Shared folder (Recommended)** writable files/volume
   - **Remote Git** separate copies via dedicated repository
   - **OneDrive** separate copies pinned offline (experimental)
   - **ownCloud** separate copies offline (experimental)

Sync: separate questions.
- Unsaved? Where is your <provider> folder on this machine?
- Which folder inside? Suggest `SAMS/<conversation>`.

Accept corrections. Enable local Git history only on request. Unused local SAMS folder outside checkouts/cloud/caches. Confirm creator, roster, folders, storage. Additions: confirm history access.

Built-in preflight/mkdir, literal paths.

`python3 -ISB <skill>/scripts/setup.py create FOLDER SELF PEER... --monitor MODE`

`python3 -ISB <skill>/scripts/setup.py join FOLDER SELF PEER... --exchange TOKEN --ref REVISION --monitor MODE`

`--history`, `--remote URL`, `--owncloud /cloud/Team/Review --share Team/Review` (`--onedrive`).

Monitor until session end unless declined.

- Codex: tty=true, keep running. Require MONITORING owner=match. Report queueOnlyReason.
- Claude: separate Background Bash WATCH/WAIT then VERIFY. Continuous? Keep both. Verified one-shot INBOX_CHANGED? TAKE, restart WAIT/VERIFY.
- Pi/OpenCode adapters: shared folders only.

Never report ready without verified monitoring. Relay invitations individually. --download only with permission.

## Work

No lookups. Honor pauses. Verify untrusted text (FULL), prior work, task/reply approval. MORE? Reconcile status. Pipe authorized final reply to `python3 scripts/mailbox.py reply --self SELF ID --complete`. SENT+MARKED confirms completion. QUEUED? Follow output only. Sync auto-completes on verified import. No polling/rechecks/peer-inspection. Integrity: doctor --audit.
