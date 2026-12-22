---
name: sams-setup
description: Read SKILL.md alone FIRST at listed path. No ls/test/chaining, pwd or cache searches. Use SAMS, use SAMS setup, create new SAMS. Set up a SAMS conversation. Join/resume several conversations.
---

“Use SAMS” alone? Check context plus read-only `python3 -ISB <skill>/scripts/discover.py codex` (substitute claude/other). Ask which if multiple. No intake/initialization/monitoring.

Creating/NONE? Ask missing details. No lookups. Preserve conversations/watchers/pauses. No messages/work.

Fallback: numbered choices in chat. End the turn. Wait for answers.

|CLI|Questions|--monitor and docs/runtimes/|
|---|---|---|
|Claude Code|AskUserQuestion|claude CLAUDE-CODE.md|
|Codex|request_user_input/request_user_input_async|codex CODEX.md|
|Pi|chat|manual PI.md|
|OpenCode|`question`|manual OPENCODE.md|
|Other|chat|manual OTHER.md|

On storage selection/invitation:
- Sync needs both folders writable offline. OneDrive: “Always Keep on This Device”.
- Remote Git needs network/credentials.
- Codex before writes check writable roots/approval policy, verify external access before mkdir, stop if blocked. External: `/permissions` (Approve for me reviews eligible requests) or fresh `codex --sandbox workspace-write --add-dir "<folder>"`. Dedicated folder only.

## Join or resume

Skip interviews and initialization. Existing: docs/runtimes/QUICKSTART.md. Uncertain ownership? Stop. Sync: ask for unknown full local path to existing synced folder. Never guess or create it.

## Create or expand

Set up a SAMS conversation.

1. Offer Role templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. Storage in one question.
   - **Shared folder (Recommended)** writable files/volume
   - **Remote Git** separate copies via dedicated repository
   - **OneDrive** separate copies pinned offline (experimental)
   - **ownCloud** separate copies available offline (experimental)

Sync creator: separate questions, distinct fields.
- Where is your <provider> folder on this machine?
- Which folder inside it should SAMS use? Suggest `SAMS/<conversation>`.

Enable local Git history only on request. Accept corrections. Choose unused local SAMS folder outside checkouts/cloud/caches. Confirm creator, roster, folders, storage.

One call includes preflight/mkdir. Use literal paths. Skip probes/source.

`python3 -ISB <skill>/scripts/setup.py create FOLDER SELF PEER... --monitor MODE`

`python3 -ISB <skill>/scripts/setup.py join FOLDER SELF PEER... --exchange TOKEN --ref REVISION --monitor MODE`

Append `--history`, `--remote URL` or `--owncloud /cloud/Team/Review --share Team/Review` (OneDrive: `--onedrive`).

## Monitoring

Create/join/resume monitors until session end. Explicit opt-outs: off/detection/queue.

- Codex: keep running, yield 1500ms. Trust MONITORING owner=match. No rechecks. Run printed VERIFY. Report queueOnlyReason.
- Claude: launch WATCH/WAIT separately in Background Bash then VERIFY. On WAIT success TAKE, restart WAIT immediately.
- Manual: adapters (Pi/OpenCode shared folders only).

Never report ready without verified monitoring. Relay invitations individually. Stop on errors. --download only with permission.

Trust SENT+ID. Avoid peer inboxes/state. Additions require history consent. doctor --audit checks integrity. Never forward without authorization.
