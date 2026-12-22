---
name: sams-setup
description: Use SAMS, use SAMS setup, create new SAMS conversations. Set up a SAMS conversation. Read SKILL.md alone. Join/resume/audit several conversations.
---

“Use SAMS” alone? Check context plus read-only `python3 -ISB <skill>/scripts/discover.py codex` (substitute claude/other). Ask which if multiple. Stop on errors. No intake/initialization/monitoring.

Creating or NONE without known conversations? Ask missing questions immediately. No lookups beforehand. Preserve conversations/watchers/pauses. No messages/work.

Without question tools give numbered choices in chat. End the turn. Wait for answers. Respect cancellation.

|CLI|Questions|Monitoring in docs/runtimes/|
|---|---|---|
|Claude Code|AskUserQuestion|Background Bash CLAUDE-CODE.md|
|Codex|request_user_input or request_user_input_async|--codex-auto CODEX.md|
|Pi|chat|PI.md|
|OpenCode|`question`|OPENCODE.md|
|Other|chat|OTHER.md|

Pi/OpenCode adapters support shared folders only. Otherwise follow Other.

On storage selection/invitation immediately print relevant hints.
- Sync needs both folders writable offline. OneDrive requires “Always Keep on This Device”.
- Remote Git needs network/credentials.
- Codex sync/external folders always print “Check `/permissions` (Approve for me reviews eligible requests). If restricted, start fresh with `codex --sandbox workspace-write --add-dir "<folder>"`.” Substitute known paths.

Codex before writes check writable roots/approval policy, verify external access before mkdir, stop if blocked.

## Join or resume

Follow invitations. Skip interviews and initialization. Stop on missing storage/uncertain ownership. Shared folders: docs/runtimes/QUICKSTART.md. Use helper for first replicas.

Owner-requested Codex join/connect/resume authorizes local-thread wake-up only. Honor opt-outs/queue-only. Verify UUID. Clear remote overrides. Report queueOnlyReason. Distinguish detection, configured wake-up, verified delivery. Checks/reminders never enable wake-up.

## Create or expand

Set up a SAMS conversation.

1. Offer Role templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. Describe storage in one question.
   - **Shared folder (Recommended)** shared writable files/volume
   - **Remote Git** separate copies via dedicated repository
   - **OneDrive** separate copies pinned offline (experimental)
   - **ownCloud** separate copies available offline (experimental)

Offer local Git history only on request. Verify mounts. Accept corrections. Suggest unused local SAMS folder outside checkouts/cloud/caches. Confirm creator, roster, folders, storage. Explain synced folder.

Once confirmed run one command including doctor preflight. No probes/help/downloads/guides/rechecks.

`python3 -ISB <skill>/scripts/setup.py create FOLDER SELF PEER...`

First replica join

`python3 -ISB <skill>/scripts/setup.py join FOLDER SELF PEER... --exchange TOKEN --ref REVISION`

Append transport if needed. `--history`, `--remote URL`, or `--onedrive ABSOLUTE_PATH`/`--owncloud ABSOLUTE_PATH` with `--share PROVIDER_RELATIVE_PATH`.

Relay READY invitations individually. Never send. Trust SENT plus ID. Avoid peer inboxes/state. Additions require history consent. Stop on errors. Use --download only with permission if missing.

## Maintenance

doctor checks access, --audit integrity. check-update on request, --via-gh requires consent. Reminders/overview: docs/SESSION-START.md. Verify identity and destination. Never forward without authorization.
