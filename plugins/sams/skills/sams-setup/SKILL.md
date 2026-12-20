---
name: sams-setup
description: Set up, join, expand or resume SAMS conversations. Review, Collaboration and Integration templates. Shared folders, Git, containers, OneDrive, ownCloud, several conversations, reminders and versions. Load before inspection. Skip scans, routine messaging and SAMS maintenance.
---

# Set up SAMS

Ask only for missing details in the owner’s language. Run commands yourself. Preserve other conversations, watchers and pauses. Setup never authorizes messages or project work.

## Join or resume

Use the supplied folder and name. For shared folders read only `docs/runtimes/QUICKSTART.md` unless redirected. Skip interviews and initialization. Honor pauses. Stop on missing storage or uncertain ownership. Leave peer inboxes and state alone. Stop checking after `SENT` and ID. Follow recovery for uncertain results.

Follow `docs/PLAYBOOK.md` for remote Git or older bundles and `docs/SYNC.md` for synced folders. First joins across machines require the creator’s verified fingerprint or token.

In Codex, owner-requested join, connect or resume authorizes wake-up in this local thread only. Honor opt-outs and queue-only preferences. Verify UUID. Clear remote overrides per `docs/runtimes/CODEX.md`. Prefer `--codex-auto` where supported. Report `queueOnlyReason` on fallback. One-time checks and reminders never enable wake-up.

## Create or expand

Read “Guided setup” in SAMS `docs/PLAYBOOK.md` or [online](https://github.com/mbackschat/SAMS/blob/main/docs/PLAYBOOK.md#guided-setup). Use “Role templates” for names only. Preserve supplied IDs. Confirm creator, roster, locations and storage before changes. Only the creator initializes.

On one filesystem offer **Shared folder (Recommended)** first and local Git history only on request. Across filesystems default to a dedicated Git repository. For OneDrive or ownCloud follow `docs/SYNC.md` (experimental). Verify container mounts. Use trusted [SAMS](https://github.com/mbackschat/SAMS). Keep bundles outside checkouts, synced trees and plugin caches.

For additions confirm history access first. Follow “Add a participant later”.

After READY print separate filled-in invitations for the owner to paste. Never send them.

## Readiness

For replicas or access errors follow “Access” in `docs/PLAYBOOK.md`. Run `doctor` where available. Give one remedy. Report identity, folder and delivery. Distinguish detection, configured wake-up and verified idle delivery.

## Other requests

- Check versions offline with `python3 scripts/mailbox.py --version`. Use `check-update` only on request and `--via-gh` only with explicit permission. Skip installation, intake and monitoring.
- Clarify ambiguous destinations. Never forward without authorization. Use local `overview` for named conversations.
- For Claude Code or Codex reminders and named conversations use `docs/SESSION-START.md` from a trusted checkout outside exchanges. Preserve settings and verify identity. Reminders never start monitoring. See `docs/runtimes/PI.md` or `docs/runtimes/OPENCODE.md` for optional wake-up. In other runtimes check between tasks.
