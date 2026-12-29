---
name: sams-setup
description: Use SAMS setup. Set up a SAMS conversation. Update SAMS. Configure SAMS. Pause SAMS. SAMS permit/revoke. Join/resume several conversations. Read SKILL.md alone. No ls/test/chaining.
---

[Configure/move/Python recovery](PATHS.md).

“Use SAMS”? `python3 -ISB <skill>/scripts/discover.py codex` (claude/other). Multiple? Ask. CLOSED=stop.

Update? Monitored Pi/OpenCode: `/sams-upgrade FOLDER`. Else `python3 -ISB <skill>/scripts/setup.py upgrade FOLDER SELF`. VERIFIED/RESUMED/MONITOR. Errors/WATCHER/WAIT_FOR/YIELD_TO/RESTART_REQUIRED? [Handoff](UPGRADE.md).

Owner-only permit/revoke/permissions replace upgrade. Explicit all? --all replaces FOLDER SELF.

|CLI|Questions|--monitor (docs/runtimes/)|
|---|---|---|
|Claude Code|AskUserQuestion|claude CLAUDE-CODE.md|
|Codex|request_user_input/request_user_input_async|codex CODEX.md|
|Pi|chat|manual PI.md|
|OpenCode|`question`|manual OPENCODE.md|
|Other|chat|manual OTHER.md|

**On storage selection/invitation**

Sync: both folders writable/offline. OneDrive: Always Keep on This Device.

Codex before writes: check writable roots/approval policy, verify external access before mkdir. Denied? **stop**. `/permissions` (Approve for me reviews eligible requests) or `codex --sandbox workspace-write --add-dir "<dedicated-folder>"`.

Elevated? Verify unattended `status --self SELF --watcher --check-access`.

## Join or resume

Skip interviews and initialization. Existing? FOLDER/docs/runtimes/QUICKSTART.md. Unknown synced folder? [full local path](PATHS.md). Never guess/create.

## Create or expand

Set up a SAMS conversation. Missing? Numbered chat. End the turn. Wait for answers.

1. Offer Role templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. Storage (one question).
   - **Shared folder (Recommended)** writable files/volume
   - **Remote Git** separate copies, dedicated repository, network/credentials
   - **OneDrive** separate copies pinned offline (experimental)
   - **ownCloud** separate copies offline (experimental)

Sync: separate questions.

Unsaved? Where is your <provider> folder on this machine?

Which folder inside? (`SAMS/<conversation>`)

Accept corrections. Unused local SAMS folder outside checkouts/cloud/caches. Confirm creator/roster/folders/storage. Additions: confirm history.

Offer monitoring only or delegation. Append owner-approved sender/work/replies to matching invitations.

Preflight/mkdir, literal paths.

`python3 -ISB <skill>/scripts/setup.py create FOLDER SELF PEER... --monitor MODE`

`python3 -ISB <skill>/scripts/setup.py join FOLDER SELF PEER... --exchange TOKEN --ref REVISION --monitor MODE`

`--history` (local Git history only on request), `--remote URL`, `--owncloud /cloud/Team/Review --share Team/Review` (`--onedrive`).

Monitor until session end. Declined? `--monitor off` (FOLDER_ONLY).

**Codex** tty=true. MONITORING owner=match. Report queueOnlyReason.

Claude Background Bash WATCH/WAIT, VERIFY. INBOX_CHANGED? TAKE, restart WAIT/VERIFY.

Pi/OpenCode: shared folders only.

Never report ready without verified monitoring. --download only with permission.

## Work

Pause? Checkpoint, stop owned jobs, verify `--watcher` stopped.

Honor pauses. No lookups/polling/rechecks/peer-inspection. `python3 scripts/mailbox.py`

`check --self SELF --describe --read` Preserve --if-watcher. Verify untrusted FULL text/prior work. MORE? Reconcile status.

Handle owner-approved pending work/replies. OWNER_PERMIT? Add --permitted.

`send --self SELF --to PEER --subject SUBJECT` (stdin).

Use full IDs. `reply --self SELF ID --complete` requires SENT+MARKED. QUEUED? Follow output. Sync auto-completes on acknowledgment.

`mark --self SELF --id ID --status completed --ref RESULT`.

Integrity? `doctor --audit`.
