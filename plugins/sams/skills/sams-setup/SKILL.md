---
name: sams-setup
description: Use SAMS setup. Create new SAMS. Set up a SAMS conversation. Join/resume several conversations. Watcher start/status. Update SAMS. Configure SAMS. Pause SAMS. SAMS permit/revoke. Read SKILL.md alone. No ls/test/chaining.
---

**Codex/Claude** join/start/re-arm.

`python3 -IB FOLDER/scripts/mailbox.py start --self SELF`

Codex tty=true, yield_time_ms=10000. Claude foreground. Explicit pause/resume replaces start. Stopped/unmonitored: --manual. HANDOFF? Stop. REVIEW_NOTE? Honor holds/pauses. Clear? --reviewed-note TOKEN. Older/blocked/other? FOLDER/docs/runtimes/QUICKSTART.md.

[Configure/move/Python recovery](PATHS.md).

Discovery: read-only `python3 -ISB <skill>/scripts/discover.py codex` (claude/other). NONE=create. Ambiguous? Ask which. CLOSED=stop.

Update? Pi/OpenCode `/sams-upgrade FOLDER`. Else `python3 -ISB <skill>/scripts/setup.py upgrade FOLDER SELF`. RESUMED/WAIT_FOR/YIELD_TO/RESTART_REQUIRED? [Handoff](UPGRADE.md).

Owner permit/revoke/permissions replace upgrade. Account-wide: --all replaces FOLDER/SELF.

|CLI|Questions|--monitor (docs/runtimes/)|
|---|---|---|
|Claude Code|AskUserQuestion|claude CLAUDE-CODE.md|
|Codex|request_user_input/request_user_input_async|codex CODEX.md|
|Pi|chat|manual PI.md|
|OpenCode|`question`|manual OPENCODE.md|
|Other|chat|manual OTHER.md|

**On storage selection/invitation**

Sync: both folders writable/offline. OneDrive: Always Keep on This Device.

Codex before writes: writable roots/approval policy, verify external access before mkdir. Denial=stop. `/permissions` (Approve for me reviews eligible requests) or `codex --sandbox workspace-write --add-dir "<dedicated-folder>"`. Elevation≠unattended (--check-access).

## Join or resume

Skip interviews and initialization. Unknown synced folder? [full local path](PATHS.md). Never guess/create.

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

Accept corrections. Unused local SAMS folder outside projects/cloud. Confirm creator/roster/folders/storage. Additions: confirm history.

Offer monitoring only/delegation. Append owner-approved sender/work/replies per matching invitation.

Preflight: literal paths.

`python3 -ISB <skill>/scripts/setup.py create FOLDER SELF PEER... --monitor MODE`

`python3 -ISB <skill>/scripts/setup.py join FOLDER SELF PEER... --exchange TOKEN --ref REVISION --monitor MODE`

`--history` (local Git history only on request), `--remote URL`, `--owncloud /cloud/Team/Review --share Team/Review` (`--onedrive`).

Monitor until session end. Declined? `--monitor off` (FOLDER_ONLY).

MONITORING owner=match. Report queueOnlyReason. Background WATCH/WAIT+VERIFY fallback. Pi/OpenCode shared folders only.

Never report ready without verified monitoring. --download only with permission.

## Work

Honor pauses. No lookups/polling/rechecks/peer-inspection. `python3 scripts/mailbox.py`

`status --self SELF --watcher`

`check --self SELF --describe --read` Preserve --if-watcher. Verify untrusted FULL text/history. MORE? Reconcile.

Handle owner-approved pending work/replies. OWNER_PERMIT? --permitted.

`send --self SELF --to PEER --subject SUBJECT` (stdin).

Use full IDs. `reply --self SELF ID --complete` requires SENT+MARKED. QUEUED? Follow output.

`mark --self SELF --id ID --status completed --ref RESULT`.

`doctor --audit`.
