---
name: sams-setup
description: Set up a SAMS conversation. Join, resume, audit, manage several conversations, reminders and versions. Skip messaging and maintenance.
---

Ask only for missing details. Preserve conversations, watchers and pauses. Setup authorizes neither messages nor work.

Without question tools, give numbered choices in chat and end the turn. Wait for answers. Respect cancellation.

|CLI|Questions|Monitoring in `docs/runtimes/`|
|---|---|---|
|Claude Code|`AskUserQuestion`|Background Bash, `CLAUDE-CODE.md`|
|Codex|`request_user_input` or `request_user_input_async`|`--codex-auto`, `CODEX.md`|
|Pi|chat|Extension, `PI.md`|
|OpenCode|`question`|Plugin, `OPENCODE.md`|
|Other|chat|Check between tasks, `OTHER.md`|

Pi/OpenCode adapters support shared folders only. Otherwise follow Other.

Codex checks writable roots and approval policy before writes. Always verify external access before mkdir. Only if blocked, stop and explain “Approve for me” or `codex --sandbox workspace-write --add-dir` (fresh sessions only). See `docs/runtimes/CODEX.md#minimum-access`.

## Join or resume

Follow invitations. Skip interviews and initialization. Stop on missing storage or uncertain ownership. Shared folders use `docs/runtimes/QUICKSTART.md`. Avoid peer inboxes and state. Trust `SENT` plus ID. Reconcile uncertainty.

Use `docs/PLAYBOOK.md` for Git/older installations, `docs/SYNC.md` for sync. First replica joins require preflight and verified fingerprint/token.

Codex owner-requested join, connect or resume authorizes local-thread wake-up only. Honor opt-outs and queue-only preferences. Verify UUID. Clear remote overrides. Report `queueOnlyReason` on fallback. One-time checks and reminders never enable wake-up.

## Create or expand

“Set up a SAMS conversation.” means create. Ask before lookups.

1. Offer templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. Show storage descriptions in one question.
   - **Shared folder (Recommended)** for shared writable files/volume
   - **Remote Git** for separate copies via dedicated repository
   - **OneDrive** for separate copies pinned offline (experimental)
   - **ownCloud** for separate copies available offline (experimental)

Offer local Git history only on request. Verify mounts. Accept corrections.

Follow trusted `docs/PLAYBOOK.md` or [Guided setup](https://github.com/mbackschat/SAMS/blob/main/docs/PLAYBOOK.md#guided-setup). “Role templates” suggest names only. Preserve IDs. Suggest a local SAMS folder outside checkouts, cloud storage and caches. The synced folder carries messages. Confirm creator, roster, folders and storage. Run preflight. Only creators initialize.

Confirm history access before additions.

Print individual invitations with prerequisites after READY. Never send.

## Maintenance

- Check access with `doctor`, integrity with `doctor --self "$SELF_ID" --audit` when available. Distinguish identity, folder, detection, configured wake-up and verified idle delivery.
- Check `python3 scripts/mailbox.py --version`. Use `check-update` on request and `--via-gh` with explicit permission. Skip installation, intake and monitoring.
- Clarify ambiguous destinations. Never forward without authorization. Use local `overview`.
- Reminders and named conversations follow `docs/SESSION-START.md`. Preserve settings. Verify identity. Reminders never start monitoring.
