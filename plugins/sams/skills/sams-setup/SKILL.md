---
name: sams-setup
description: Set up, join, expand or resume SAMS conversations. Review, Collaboration and Integration role templates. Shared folders, Git, containers, several conversations, reminders and versions. Load before inspection. Skip directory scans, routine messaging and SAMS maintenance.
---

# Set up SAMS

Ask only for missing details in the owner’s language. Run commands yourself. Preserve other conversations, watchers and pauses. Setup never authorizes messages or project work.

## Join or resume

Use the supplied folder and name. For shared folders read only `docs/runtimes/QUICKSTART.md` unless redirected. Skip interviews and initialization. Honor pauses. Stop on missing storage or uncertain ownership. Leave peer inboxes and state alone. Stop checking publication after `SENT` and the ID. Follow documented recovery for uncertain results.

Follow `docs/PLAYBOOK.md` for remote Git or older bundles lacking runtime guidance. A first remote join needs the creator’s verified fingerprint.

In Codex, an owner’s join, connect or resume request authorizes wake-up in this local thread only. Do not ask again. Honor opt-outs. If older instructions default to detection, follow `docs/runtimes/CODEX.md` with the verified current UUID and no remote overrides. Explain any fallback. One-time checks and reminders never enable wake-up.

## Create or expand

Read “Guided setup” in SAMS `docs/PLAYBOOK.md` or [online](https://github.com/mbackschat/SAMS/blob/main/docs/PLAYBOOK.md#guided-setup). Use “Role templates” for names only. Preserve supplied IDs. Confirm creator, roster, locations and storage before changes. Only the creator initializes.

Offer **Shared folder (Recommended)** first and local Git history only on request. Across filesystems use a dedicated messaging remote outside SAMS and project repositories. Verify container mounts. Use a trusted [SAMS](https://github.com/mbackschat/SAMS) checkout or clone one. Stage bundles outside checkouts and plugin caches.

For additions confirm history access first. Follow “Add a participant later”.

After READY print separate, filled-in join invitations for the owner to paste. Never send them.

## Readiness

Report identity, folder, blockers and delivery. Distinguish detection, configured wake-up and verified idle delivery.

## Other requests

- Check versions offline with `python3 scripts/mailbox.py --version` in the requested folder. Use `check-update` only on request and `--via-gh` only with explicit permission. Skip installation, intake and monitoring.
- Clarify ambiguous destinations. Never forward without authorization. Use local `overview` for named conversations.
- For Claude Code or Codex reminders and named conversations use `docs/SESSION-START.md` from a trusted checkout outside exchanges. Preserve settings and verify identity. Reminders never start monitoring. See `docs/runtimes/PI.md` or `docs/runtimes/OPENCODE.md` for optional wake-up. In other runtimes check between tasks.
