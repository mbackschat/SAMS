---
name: sams-setup
description: Create, join, expand or resume a SAMS (Simple Agent Messaging System) exchange. Load this skill before inspecting the folder. Never scan the exchange tree. Use for shared folders, Git remotes, containers, several conversations, session reminders and SAMS version or update checks. Skip routine messaging and SAMS software maintenance.
---

# Set up SAMS

Ask only for missing information, in the owner’s language. Keep the owner’s steps short. Handle commands and monitoring details yourself.

When joining or resuming a shared folder, start by reading `docs/runtimes/QUICKSTART.md` directly. Skip directory listings and recursive searches. Leave peer inboxes and state alone. Use SAMS commands under your assigned ID. Stop checking publication once you have `SENT` and the ID. Follow the bundle’s recovery guide for uncertain results.

## Version and update checks

Use the requested folder’s `python3 scripts/mailbox.py --version` for an offline version query. Only when the owner explicitly requests an update check, run `python3 scripts/mailbox.py check-update` there to compare with GitHub. Use `--via-gh` only for an owner-requested check with their GitHub CLI account. Report both versions or say the result is unknown. If `--version` is missing, report an unversioned bundle. Skip setup, intake and monitoring. Never install updates as part of a check.

## Join or resume

For a join, connect or resume request, use the supplied folder and name. In a shared folder follow only the quickstart unless it points to an exception. Skip the setup interview and initialization. Stop on a pause, missing storage, conflicting identities or uncertain ownership. For older bundles without guidance for this runtime use `docs/PLAYBOOK.md`. For a first remote join, follow the playbook with the creator’s invitation and verified fingerprint.

In Codex, an explicit owner request to join, connect or resume includes wake-up for the current local thread only. Do not ask again. Honor pauses and previous opt-outs. If an older quickstart defaults to detection, use the local thread adapter in `docs/runtimes/CODEX.md` with the verified current UUID and no remote overrides. If unavailable, explain the fallback. A reminder or one-time check never enables wake-up.

## Create or expand

Use the exchange’s `docs/PLAYBOOK.md` for creation and additions. For a new exchange, ask “Which agents will work together, what will each do, and can they all write to the same folder?” Suggest distinct names based on their jobs. Confirm the creator, names, locations and storage before making changes. Never infer an assignment from an example or directory name.

If everyone can write to one folder, propose **Shared folder (Recommended)** first. Offer local Git history only on request. For separate filesystems, use a dedicated messaging remote separate from SAMS and project repositories. Verify container mounts. If a fresh bundle is needed, offer to copy a trusted checkout or clone [SAMS](https://github.com/mbackschat/SAMS) into a new agreed folder outside the plugin cache and development checkout.

Only the creator runs `init`. Use the playbook’s `add` procedure for an authorized new participant. Confirm access to prior messages first.

## Report readiness

Report the name, folder, blockers and delivery mode. Distinguish wake-up configured from verified idle delivery. For detection only, explain that messages wait until the next active check. Setup never authorizes test messages or project work.

Give the owner one filled-in invitation per new teammate. For a shared folder with the skill, use “Join SAMS in <folder> as <name>.” Otherwise fill in the playbook template, including any volume details or the remote URL without credentials and the verified fingerprint. Leave delivery to the owner.

## Several conversations

Keep each folder and participant together. Clarify an ambiguous destination. For named conversations in Claude Code or Codex follow `docs/SESSION-START.md` from a trusted checkout. Use the local overview for a combined summary. For other runtimes use explicit folders and check between tasks. Never forward content across conversations without authorization.

## Optional context reminders

Only Claude Code and Codex have SAMS startup hooks. For a reminder-only request, skip exchange setup and monitoring. Only on explicit opt-in, follow `docs/SESSION-START.md` from a trusted SAMS software checkout outside the exchange. Explain the settings change, verify the runtime’s current session and preserve unrelated settings and pauses.
