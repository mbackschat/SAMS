---
name: sams-setup
description: Read SKILL.md alone FIRST. No ls/test/chaining. Update SAMS checks folders itself. Use SAMS, use SAMS setup, create new SAMS. Set up a SAMS conversation. Join/resume several conversations.
---

“Use SAMS”? read-only `python3 -ISB <skill>/scripts/discover.py codex` (substitute claude/other). Multiple? Ask which. No intake/initialization/monitoring.

“Update SAMS”? Monitored Pi/OpenCode: owner enters `/sams-upgrade FOLDER`. Otherwise `python3 -ISB <skill>/scripts/setup.py upgrade FOLDER SELF` once. Automatic coordination. Trust VERIFIED/RESUMED. Preserve pauses. Errors/WAIT_FOR/YIELD_TO? [Handoff](UPGRADE.md). No scans/rechecks.

Creating/NONE? No lookups. Ask missing details. Preserve conversations/watchers/pauses. No messages/work.

Fallback: numbered chat. End the turn. Wait for answers.

|CLI|Questions|--monitor and docs/runtimes/|
|---|---|---|
|Claude Code|AskUserQuestion|claude CLAUDE-CODE.md|
|Codex|request_user_input/request_user_input_async|codex CODEX.md|
|Pi|chat|manual PI.md|
|OpenCode|`question`|manual OPENCODE.md|
|Other|chat|manual OTHER.md|

On storage selection/invitation:
- Sync: both folders writable offline. OneDrive: “Always Keep on This Device”.
- Git: network/credentials.
- Codex before writes check writable roots/approval policy, verify external access before mkdir, stop on denial. `/permissions` (Approve for me reviews eligible requests) or restart `codex --sandbox workspace-write --add-dir "<folder>"`. Dedicated folder only.

## Join or resume

Skip interviews and initialization. Read FOLDER/docs/runtimes/QUICKSTART.md. Uncertain ownership? Stop. Ask missing synced folder’s full local path. Never guess/create it.

## Create or expand

Set up a SAMS conversation.

1. Offer Role templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. Storage in one question.
   - **Shared folder (Recommended)** writable files/volume
   - **Remote Git** separate copies via dedicated repository
   - **OneDrive** separate copies pinned offline (experimental)
   - **ownCloud** separate copies available offline (experimental)

Sync creator: separate questions.
- Where is your <provider> folder on this machine?
- Which folder inside it should SAMS use? Suggest `SAMS/<conversation>`.

Enable local Git history only on request. Accept corrections. Unused local SAMS folder outside checkouts/cloud/caches. Confirm creator, roster, folders, storage.

Built-in preflight/mkdir. Use literal paths. Skip probes/source.

`python3 -ISB <skill>/scripts/setup.py create FOLDER SELF PEER... --monitor MODE`

`python3 -ISB <skill>/scripts/setup.py join FOLDER SELF PEER... --exchange TOKEN --ref REVISION --monitor MODE`

Append `--history`, `--remote URL` or `--owncloud /cloud/Team/Review --share Team/Review` (or `--onedrive`).

## Monitoring

Monitor until session end. Explicit opt-outs: off/detection/queue.

- Codex: tty=true, keep running (yield 1500ms). Trust MONITORING owner=match. No rechecks. Run printed VERIFY. Report queueOnlyReason.
- Claude: separate Background Bash WATCH/WAIT then VERIFY. On WAIT success TAKE, restart WAIT immediately.
- Pi/OpenCode adapters: shared folders only.

Never report ready without verified monitoring. Relay invitations individually. Stop on errors. --download only with permission.

Trust SENT+ID. Avoid peer inboxes/state. Additions require history consent. doctor --audit checks integrity. Never forward without authorization.
