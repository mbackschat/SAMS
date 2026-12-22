---
name: sams-setup
description: Use SAMS, use SAMS setup, create new SAMS conversations. Set up a SAMS conversation. Join/resume, audit, manage several conversations/reminders/versions.
---

“Use SAMS” alone? Check context plus read-only `python3 -ISB <skill>/scripts/discover.py codex` in project (substitute claude/other). Never infer storage. Ask which if multiple. Stop on errors. No intake/initialization/monitoring.

Creating or NONE without known conversations? Ask missing questions immediately. No lookups until answered.

Preserve conversations/watchers/pauses. Setup excludes messages/work.

Without question tools give numbered choices in chat. End the turn. Wait for answers. Respect cancellation.

|CLI|Questions|Monitoring in `docs/runtimes/`|
|---|---|---|
|Claude Code|`AskUserQuestion`|Background Bash, `CLAUDE-CODE.md`|
|Codex|`request_user_input` or `request_user_input_async`|`--codex-auto`, `CODEX.md`|
|Pi|chat|Extension, `PI.md`|
|OpenCode|`question`|Plugin, `OPENCODE.md`|
|Other|chat|Check between tasks, `OTHER.md`|

Pi/OpenCode adapters support shared folders only. Otherwise follow Other.

On storage selection/invitation **print relevant hints immediately**.
- Sync needs both folders writable and files offline. OneDrive requires “Always Keep on This Device”.
- Remote Git needs network/credentials.
- Codex sync/external folders always print “Check `/permissions` (Approve for me reviews eligible requests). If restricted, start fresh with `codex --sandbox workspace-write --add-dir "<folder>"`.” Substitute known paths.

In Codex before writes check writable roots/approval policy, verify external access before mkdir, stop if blocked.

## Join or resume

Follow invitations. Skip interviews and initialization. Stop on missing storage/uncertain ownership. Shared folders follow `docs/runtimes/QUICKSTART.md`. Avoid peer inboxes/state. Trust `SENT` plus ID. Reconcile uncertainty.

Use `docs/PLAYBOOK.md` (Git/legacy), `docs/SYNC.md` (sync). First replica joins require preflight and verified fingerprint/token.

Owner-requested Codex join/connect/resume authorizes local-thread wake-up only. Honor opt-outs/queue-only. Verify UUID. Clear remote overrides. Report `queueOnlyReason`. Checks/reminders never enable wake-up.

## Create or expand

Set up a SAMS conversation.

1. Offer templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. Describe storage in one question.
   - **Shared folder (Recommended)** shared writable files/volume
   - **Remote Git** separate copies via dedicated repository
   - **OneDrive** separate copies pinned offline (experimental)
   - **ownCloud** separate copies available offline (experimental)

Offer local Git history only on request. Verify mounts. Accept corrections.

Follow [Guided setup](https://github.com/mbackschat/SAMS/blob/main/docs/PLAYBOOK.md#guided-setup). Role templates suggest names only. Preserve IDs. Suggest a local SAMS folder outside checkouts/cloud/caches. Explain synced folder contents. Confirm creator, roster, folders, storage. Run preflight. Only creators initialize.

Confirm history access before additions. Print individual invitations with prerequisites after READY. Never send.

## Maintenance

- `doctor` checks access, `doctor --self "$SELF_ID" --audit` integrity. Distinguish detection, configured wake-up and verified delivery.
- `python3 scripts/mailbox.py --version`. `check-update` on request, `--via-gh` with explicit permission. Skip installation/intake/monitoring.
- Reminders/conversations/`overview` follow `docs/SESSION-START.md`. Verify identity/destination. Never forward without authorization.
