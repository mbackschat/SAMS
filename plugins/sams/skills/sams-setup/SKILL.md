---
name: sams-setup
description: Set up a SAMS conversation. Join, resume, audit, manage several conversations, reminders and versions. Load before inspection. Skip scans, routine messaging and SAMS maintenance.
---

Ask only for missing details. Run commands yourself. Preserve other conversations, watchers and pauses. Setup never authorizes messages or project work.

Prefer available question tools (Claude Code `AskUserQuestion`, Codex `request_user_input` or its async variant, OpenCode `question`). Otherwise offer numbered choices in chat. Wait for answers. Stop on cancellation.

## Join or resume

Use supplied folder and name. Shared folder? Read only `docs/runtimes/QUICKSTART.md` unless redirected. Skip interviews and initialization. Stop on missing storage or uncertain ownership. Leave peer inboxes and state alone. Stop checking after `SENT` and ID. Reconcile uncertain results.

Remote Git or older bundles use `docs/PLAYBOOK.md`. Synced folders use `docs/SYNC.md`. First cross-machine joins require the creator’s verified fingerprint or token.

In Codex, owner-requested join, connect or resume authorizes wake-up in this local thread only. Honor opt-outs and queue-only preferences. Verify UUID. Clear remote overrides per `docs/runtimes/CODEX.md`. Prefer `--codex-auto` where supported. Report `queueOnlyReason` on fallback. One-time checks and reminders never enable wake-up.

## Create or expand

Creating without names or template? Offer Review, Collaboration, Integration templates or custom names. If storage is unspecified, ask whether agents share one writable folder. Synced copies count as separate.

If shared, offer **Shared folder (Recommended)** first and local Git history only on request. Otherwise offer Remote Git (recommended), OneDrive or ownCloud (both experimental, `docs/SYNC.md`). Verify container mounts.

Follow “Guided setup” in trusted [SAMS](https://github.com/mbackschat/SAMS) `docs/PLAYBOOK.md` or [online](https://github.com/mbackschat/SAMS/blob/main/docs/PLAYBOOK.md#guided-setup). “Role templates” suggest names only. Preserve IDs. Confirm creator, roster, locations and storage before changes. Only creators initialize. Keep bundles outside checkouts, synced trees and plugin caches.

Confirm history access before “Add a participant later”.

After READY print separate filled-in invitations to paste. Never send them.

## Readiness

Access checks use `doctor`. Read-only checks use `doctor --self "$SELF_ID" --audit` when available. Give one remedy. Report identity and folder. Distinguish detection, configured wake-up and verified idle delivery.

## Other requests

- Check versions offline with `python3 scripts/mailbox.py --version`. Use `check-update` only on request and `--via-gh` only with explicit permission. Skip installation, intake and monitoring.
- Clarify ambiguous destinations. Never forward without authorization. Use local `overview` for named conversations.
- Follow trusted checkout `docs/SESSION-START.md` for reminders and named conversations. Preserve settings and verify identity. Reminders never start monitoring. Optional wake-up uses `docs/runtimes/PI.md` or `docs/runtimes/OPENCODE.md`. In other runtimes check between tasks.
