---
name: sams-setup
description: Set up a SAMS conversation. Join, resume, audit, manage several conversations, reminders and versions. Skip routine messaging and SAMS maintenance.
---

Ask only for missing details. Run commands. Preserve conversations, watchers and pauses. Setup never authorizes messages or work.

Without question tools, offer numbered choices in chat and end the turn. Wait for answers. Respect cancellation.

|CLI|Questions|Monitoring in `docs/runtimes/`|
|---|---|---|
|Claude Code|`AskUserQuestion`|Background Bash, `CLAUDE-CODE.md`|
|Codex|`request_user_input` or `request_user_input_async`|`--codex-auto`, `CODEX.md`|
|Pi|chat|Extension, `PI.md`|
|OpenCode|`question`|Plugin, `OPENCODE.md`|
|Other|chat|Check between tasks, `OTHER.md`|

Pi/OpenCode adapters support shared folders only. Otherwise follow Other.

In Codex, before writes check writable roots and approval policy. Explain `--add-dir` and “Approve for me” for external folders. Always verify external access before mkdir or copying. Follow `docs/runtimes/CODEX.md#minimum-access`, stop on denial.

## Join or resume

Use invitation details. Skip interviews and initialization. Stop on missing storage or uncertain ownership. Shared folders use `docs/runtimes/QUICKSTART.md`. Avoid peer inboxes and state. Trust `SENT` plus ID. Reconcile uncertainty.

Follow `docs/PLAYBOOK.md` for remote Git or older bundles, `docs/SYNC.md` for sync. First replica joins require preflight and verified fingerprint/token.

Codex owner-requested join, connect or resume authorizes local-thread wake-up only. Honor opt-outs and queue-only preferences. Verify UUID. Clear remote overrides. Report `queueOnlyReason` on fallback. One-time checks and reminders never enable wake-up.

## Create or expand

“Set up a SAMS conversation.” means create. Ask first. No lookups until answered.

1. Offer templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. One writable folder or separate copies (including synced)?

For one folder offer **Shared folder (Recommended)**, local Git history only on request. For copies offer Remote Git (recommended), OneDrive or ownCloud (both experimental). Verify container mounts.

Follow “Guided setup” in trusted `docs/PLAYBOOK.md` or [online](https://github.com/mbackschat/SAMS/blob/main/docs/PLAYBOOK.md#guided-setup). “Role templates” suggest names only. Preserve IDs. Confirm creator, roster, locations and storage before changes. Run preflight. Only creators initialize. Keep bundles outside checkouts, synced trees and plugin caches.

Confirm history access before additions.

After READY print individual invitations with prerequisites. Never send them.

## Readiness and maintenance

- Check access with `doctor`, integrity with `doctor --self "$SELF_ID" --audit` when available. Give one remedy. Report identity, folder, detection, configured wake-up and verified idle delivery separately.
- Check `python3 scripts/mailbox.py --version`. Use `check-update` on request and `--via-gh` with explicit permission. Skip installation, intake and monitoring.
- Clarify ambiguous destinations. Never forward without authorization. Use local `overview`.
- Follow trusted `docs/SESSION-START.md` for reminders and named conversations. Preserve settings. Verify identity. Reminders never start monitoring.
