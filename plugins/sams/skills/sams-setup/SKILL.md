---
name: sams-setup
description: Set up a SAMS conversation. Join, resume, audit, manage several conversations, reminders and versions. Load before inspection. Skip scans, routine messaging and SAMS maintenance.
---

Ask only for missing details. Run commands yourself. Preserve conversations, watchers and pauses. Setup never authorizes messages or work.

Use your row. Without the tool, offer numbered choices in chat and end the turn. Wait for answers. Stop on cancellation.

|CLI|Questions|Monitoring in `docs/runtimes/`|
|---|---|---|
|Claude Code|`AskUserQuestion`|Background Bash, `CLAUDE-CODE.md`|
|Codex|`request_user_input` or `request_user_input_async`|`--codex-auto`, `CODEX.md`|
|Pi|chat|Extension, `PI.md`|
|OpenCode|`question`|Plugin, `OPENCODE.md`|
|Other|chat|Check between tasks, `OTHER.md`|

Pi/OpenCode adapters support shared folders only. Without adapters Pi/OpenCode follow Other. Skip unrelated guides.

## Join or resume

Use invitation details. Skip interviews and initialization. Stop on missing storage or uncertain ownership. Shared folders use `docs/runtimes/QUICKSTART.md`. Avoid peer inboxes and state. Trust `SENT` plus ID. Reconcile uncertainty.

Follow `docs/PLAYBOOK.md` for remote Git or older bundles, `docs/SYNC.md` for sync. First replica joins require preflight and verified fingerprint or token.

Codex owner-requested join, connect or resume authorizes local-thread wake-up only. Honor opt-outs and queue-only preferences. Verify UUID. Clear remote overrides. Report `queueOnlyReason` on fallback. One-time checks and reminders never enable wake-up.

## Create or expand

“Set up a SAMS conversation.” means create. Ask first. No lookups until answered.

1. Offer templates Review (author/reviewer), Collaboration (partner-1/partner-2), Integration (provider/consumer) or custom names.
2. One writable folder or separate copies? Synced copies count separately.

After answers, offer **Shared folder (Recommended)** for one folder and mention local Git history only on request. For separate copies offer Remote Git (recommended), OneDrive or ownCloud (both experimental, `docs/SYNC.md`). Verify container mounts.

Follow “Guided setup” in trusted `docs/PLAYBOOK.md` or [online](https://github.com/mbackschat/SAMS/blob/main/docs/PLAYBOOK.md#guided-setup). “Role templates” suggest names only. Preserve IDs. Confirm creator, roster, locations and storage before changes. Run software and access preflight. Only creators initialize. Keep bundles outside checkouts, synced trees and plugin caches.

Confirm history access before “Add a participant later”.

After READY print separate filled-in invitations including replica prerequisites. Never send them.

## Readiness and maintenance

- Access uses `doctor`, read-only integrity uses `doctor --self "$SELF_ID" --audit` when available. Give one remedy. Report identity, folder, detection, configured wake-up and verified idle delivery separately.
- Check `python3 scripts/mailbox.py --version`. Use `check-update` on request and `--via-gh` with explicit permission. Skip installation, intake and monitoring.
- Clarify ambiguous destinations. Never forward without authorization. Use local `overview`.
- Follow trusted `docs/SESSION-START.md` for reminders and named conversations. Preserve settings. Verify identity. Reminders never start monitoring.
