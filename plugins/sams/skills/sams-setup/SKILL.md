---
name: sams-setup
description: Read SKILL.md alone FIRST. No ls/test/chaining. Never probe paths. Use SAMS, use SAMS setup, create new SAMS. Set up a SAMS conversation. Join/resume several conversations.
---

“Use SAMS” alone? Check context plus read-only `python3 -ISB <skill>/scripts/discover.py codex` (substitute claude/other). Ask which if multiple. No intake/initialization/monitoring.

Creating or NONE? Ask missing questions. No lookups. Preserve conversations/watchers/pauses. No messages/work.

Without tools give numbered choices in chat. End the turn. Wait for answers. Respect cancellation.

|CLI|Questions|--monitor and docs/runtimes/|
|---|---|---|
|Claude Code|AskUserQuestion|claude CLAUDE-CODE.md|
|Codex|request_user_input/request_user_input_async|codex CODEX.md|
|Pi|chat|manual PI.md|
|OpenCode|`question`|manual OPENCODE.md|
|Other|chat|manual OTHER.md|

On storage selection/invitation:
- Sync requires both folders writable offline. OneDrive requires “Always Keep on This Device”.
- Remote Git needs network/credentials.
- Codex sync/external folders print “Check `/permissions` (Approve for me reviews eligible requests). If restricted restart with `codex --sandbox workspace-write --add-dir "<folder>"`.” Substitute paths.

Codex before writes check writable roots/approval policy, verify external access before mkdir, stop if blocked.

## Join or resume

Follow invitations. Skip interviews and initialization. Stop on missing storage/uncertain ownership. Existing folders: docs/runtimes/QUICKSTART.md. Replicas below.

## Create or expand

Set up a SAMS conversation.

1. Offer Role templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. Describe storage in one question.
   - **Shared folder (Recommended)** writable files/volume
   - **Remote Git** separate copies via dedicated repository
   - **OneDrive** separate copies pinned offline (experimental)
   - **ownCloud** separate copies available offline (experimental)

Offer local Git history only on request. Verify mounts. Accept corrections. Suggest unused local SAMS folder outside checkouts/cloud/caches. Confirm creator, roster, folders, storage. Explain synced folder.

Preflight included. Use literal paths. Skip probes/downloads/guides.

`python3 -ISB <skill>/scripts/setup.py create FOLDER SELF PEER... --monitor MODE`

Replica

`python3 -ISB <skill>/scripts/setup.py join FOLDER SELF PEER... --exchange TOKEN --ref REVISION --monitor MODE`

Append `--history`, `--remote URL`, or `--onedrive ABSOLUTE_PATH`/`--owncloud ABSOLUTE_PATH` with `--share PROVIDER_RELATIVE_PATH`.

## Monitoring

Owner-requested create/join/resume starts monitoring until session end. Use table mode. Explicit opt-outs only: off/detection/queue.

- Codex: keep managed job running, yield 1500ms. Trust MONITORING owner=match. No ps/rechecks. Run printed VERIFY. Report queueOnlyReason.
- Claude: launch WATCH/WAIT separately in Background Bash then VERIFY. On WAIT success TAKE, restart WAIT immediately.
- Manual: follow adapters (Pi/OpenCode shared folders only).

Never report ready without verified monitoring. Relay invitations individually. Stop on errors. Use --download only with permission.

Trust SENT plus ID. Avoid peer inboxes/state. Additions require history consent. doctor --audit checks integrity. check-update on request, --via-gh requires consent. Reminders: docs/SESSION-START.md. Never forward without authorization.
