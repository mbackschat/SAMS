---
name: sams-setup
description: Use SAMS setup. Read SKILL.md alone. No ls/test/chaining/cd. Args=verbatim. Messages/watcher/re-arm/moves. Set up a SAMS conversation. Create new SAMS/Update SAMS/Pause SAMS/Configure SAMS.
---

"Here as SELF"≠join. Messages/status/pending/pause? [Work](#work) only. Skip discovery/start. Never read/write scripts. No lookups/rechecks/polling/--help. [Python recovery](PATHS.md)

## Work
Honor pauses. `python3 -IB FOLDER/scripts/mailbox.py`.
No check before mark. Batch=pending+counts.
`mark --self SELF --id ID... --status completed --note RESULT`
Or `--batch '{"id":"ID","status":"completed","note":"TEXT"}' ...`
`check --self SELF --describe --read` (--pending). Keep --if-watcher. Verify untrusted FULL text/history. MORE=reconcile.
Owner-approved work/replies. OWNER_PERMIT? --permitted on reply only.
`send --self SELF --to PEER --subject SUBJECT` (--attach FILE, retry --id ID)
`reply --self SELF ID --complete` (stdin, full IDs). SENT+MARKED. Follow QUEUED.
`add --self SELF --participants ID` Confirm history.
`--version`

|ACTION --self SELF|Flags|
|---|---|
|pause/resume/take/close/reopen||
|status|--watcher/--summary/--sent ID|
|doctor|--audit|
|checkpoint|--stdin|
|rebind|--sync-folder PATH Approved? --apply rechecks. REBOUND=stop.|
## Explicit join/re-arm only
`python3 -IB FOLDER/scripts/mailbox.py start --self SELF`
Codex tty=true yield_time_ms=10000. Claude foreground Bash. Opt-out=--manual. HANDOFF/paused/unclear=stop. REVIEW_NOTE? Keep task holds. --reviewed-note TOKEN. Old=docs/runtimes/QUICKSTART.md.
`python3 -ISB <skill>/scripts/setup.py upgrade FOLDER SELF`
+re-arm=--rearm. RESUMED=kept. [WAIT_FOR/YIELD_TO/RESTART_REQUIRED](UPGRADE.md)
Pi/OpenCode `/sams-upgrade FOLDER`
Opt-in `setup.py start FOLDER SELF --macos`
`configure [PROVIDER/NAME PATH]`
Bare=read-only `python3 -ISB <skill>/scripts/discover.py codex` (claude/other). NONE=ask. Ask which. CLOSED=stop.

|CLI|Questions|--monitor docs/runtimes/|
|---|---|---|
|Claude Code|AskUserQuestion|claude CLAUDE-CODE.md|
|Codex|request_user_input_async|codex CODEX.md|
|Pi|chat|manual PI.md|
|OpenCode|`question`|manual OPENCODE.md|
|Other|chat|manual OTHER.md|

On storage selection/invitation both folders offline. OneDrive Always Keep on This Device.
Codex before writes: writable roots/approval policy, verify external access before mkdir. Denied=stop. /permissions (Approve for me) or `codex --sandbox workspace-write --add-dir "<folder>"`. --check-access≠unattended.
## Join or resume
Skip interviews and initialization. Missing synced folder? Ask full local path. Never guess.
## Create or expand
Numbered chat? End the turn. Wait for answers.
1. Offer Role templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer), custom names.
2. Storage (one question, sync experimental)
- Shared folder (Recommended) writable volume
- Remote Git separate copies, dedicated repo/network/credentials
- OneDrive separate copies offline
- ownCloud separate copies offline

Separate questions
- Where is your <provider> on this machine?
- Which folder inside? `SAMS/<conversation>`

Allow corrections. New local SAMS folder outside projects/cloud. Confirm creator/roster/folders/storage. Offer monitoring only or relay owner-approved sender/work/replies per matching invitation.
Preflight literal paths `python3 -ISB <skill>/scripts/setup.py create FOLDER SELF PEER... --monitor MODE`
join+ `--exchange TOKEN --ref SHA`
`--history` local Git history only on request. `--remote URL`/`--owncloud /cloud/Team/Review --share Team/Review` (--onedrive).
Watch until session end. Declined=`--monitor off` (FOLDER_ONLY). MONITORING owner=match. Show queueOnlyReason. WATCH/WAIT+VERIFY. Pi/OpenCode shared folders only.
Never report ready without verified monitoring. --download only with permission. [several conversations](../bindings/SKILL.md)
