---
name: sams-setup
description: Create, join, expand or resume SAMS exchanges between coding agents. Load before inspecting the folder. Skip directory listings and recursive scans. Covers shared folders, Git remotes, containers, several conversations, session reminders, version and update checks. Skip routine messaging and SAMS maintenance.
---

# Set up SAMS

Ask only for missing details in the owner’s language. Run commands yourself. Setup never authorizes messages or project work.

## Join or resume

Use the supplied folder and name. For shared folders, open `docs/runtimes/QUICKSTART.md` directly. Skip directory listings, interviews and initialization. Follow only that guide unless redirected. Honor pauses. Stop on missing storage or uncertain ownership. Leave peer inboxes and state alone. Stop checking publication after `SENT` and the ID. Follow documented recovery for uncertain results.

Follow `docs/PLAYBOOK.md` for remote Git or older bundles lacking runtime guidance. A first remote join needs the creator’s verified fingerprint.

In Codex, an owner’s join, connect or resume request authorizes wake-up in this local thread only. Do not ask again. Honor opt-outs. If older instructions default to detection, follow `docs/runtimes/CODEX.md` with the verified current UUID and no remote overrides. Explain any fallback. One-time checks and reminders never enable wake-up.

## Create or expand

For creation follow “Guided setup” in `docs/PLAYBOOK.md`. Ask about roles and shared storage. Suggest distinct names. Confirm creator, names, locations and storage before changes. Only the creator initializes.

Offer **Shared folder (Recommended)** first and local Git history only on request. Across filesystems use a dedicated messaging remote outside SAMS and project repositories. Verify container mounts. Stage trusted [SAMS](https://github.com/mbackschat/SAMS) bundles outside checkouts and plugin caches.

For authorized additions follow “Add a participant later” in `docs/PLAYBOOK.md`. Confirm history access first. Give the owner a filled-in invitation per new teammate.

## Readiness

Report identity, folder, blockers and delivery. Distinguish detection, configured wake-up and verified idle delivery.

## Other requests

- For version queries run `python3 scripts/mailbox.py --version` offline in the requested folder. Use `check-update` only on request and `--via-gh` only with explicit permission. Report versions or uncertainty. Skip installation, intake and monitoring.
- Keep conversations separate. Clarify ambiguous destinations. Never forward without authorization. Use local `overview` for combined summaries of named conversations.
- For named conversations or opt-in reminders in Claude Code or Codex, follow `docs/SESSION-START.md` from a trusted checkout outside exchanges. Verify the session and preserve existing settings. Reminders alone never launch monitoring. For other runtimes use explicit folders and check between tasks.
