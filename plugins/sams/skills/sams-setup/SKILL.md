---
name: sams-setup
description: Use SAMS, use SAMS setup, create new SAMS conversations. Set up a SAMS conversation. Join/resume, audit, manage several conversations/reminders/versions.
---

For “use sams” alone, check known conversations and run read-only `python3 -ISB <skill>/scripts/discover.py codex` from project (substitute claude/other). Report candidates without guessing storage. Ask which if multiple. Stop on errors. No intake, initialization or monitoring.

For creation or NONE without known conversations, **ask missing setup questions immediately**. No lookups, commands or guides before answers.

Preserve conversations, watchers and pauses. Setup authorizes no messages or work.

Without question tools, give numbered choices in chat. End the turn. Wait for answers. Respect cancellation.

|CLI|Questions|Monitoring in `docs/runtimes/`|
|---|---|---|
|Claude Code|`AskUserQuestion`|Background Bash, `CLAUDE-CODE.md`|
|Codex|`request_user_input` or `request_user_input_async`|`--codex-auto`, `CODEX.md`|
|Pi|chat|Extension, `PI.md`|
|OpenCode|`question`|Plugin, `OPENCODE.md`|
|Other|chat|Check between tasks, `OTHER.md`|

Pi/OpenCode adapters support shared folders only. Otherwise follow Other.

Codex checks writable roots and approval policy before writes. Then verify external access before mkdir. Only if blocked, stop and explain “Approve for me” or fresh `codex --sandbox workspace-write --add-dir`. See `docs/runtimes/CODEX.md#minimum-access`.

## Join or resume

Follow invitations. Skip interviews and initialization. Stop on missing storage/uncertain ownership. Shared folders use `docs/runtimes/QUICKSTART.md`. Avoid peer inboxes/state. Trust `SENT` plus ID. Reconcile uncertainty.

Use `docs/PLAYBOOK.md` (Git/legacy) or `docs/SYNC.md`. First replica joins require preflight and verified fingerprint/token.

Owner-requested Codex join/connect/resume authorizes local-thread wake-up only. Honor opt-outs and queue-only preferences. Verify UUID. Clear remote overrides. Report `queueOnlyReason`. Checks/reminders never enable wake-up.

## Create or expand

“Use SAMS setup” or “Set up a SAMS conversation.”

1. Offer templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. Describe storage in one question.
   - **Shared folder (Recommended)** shared writable files/volume
   - **Remote Git** separate copies via dedicated repository
   - **OneDrive** separate copies pinned offline (experimental)
   - **ownCloud** separate copies available offline (experimental)

Offer local Git history only on request. Verify mounts. Accept corrections.

Follow trusted `docs/PLAYBOOK.md` or [Guided setup](https://github.com/mbackschat/SAMS/blob/main/docs/PLAYBOOK.md#guided-setup). Role templates suggest names only. Preserve IDs. Suggest a local SAMS folder outside checkouts, cloud storage and caches. The synced folder carries messages. Confirm creator, roster, folders and storage. Run preflight. Only creators initialize.

Confirm history access before additions. Print individual invitations with prerequisites after READY. Never send.

## Maintenance

- `doctor` checks access, `doctor --self "$SELF_ID" --audit` integrity. Distinguish detection, configured wake-up and verified delivery.
- `python3 scripts/mailbox.py --version`. `check-update` on request, `--via-gh` with explicit permission. Skip installation/intake/monitoring.
- Follow `docs/SESSION-START.md` for reminders/conversations/`overview`. Verify identity/destination. Never forward without authorization.
