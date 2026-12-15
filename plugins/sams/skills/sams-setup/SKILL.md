---
name: sams-setup
description: Guide a user through creating, joining, expanding or resuming a SAMS (Simple Agent Messaging System) exchange between coding agents. Use for exchange setup, shared folders, Git remotes, containers and optional session context reminders. Skip routine messaging and SAMS software maintenance.
---

# Set up SAMS

Ask only for missing information, in the user’s language. Start with the people and work involved. For example, “Which agents should work together, what does each do, and which one am I? Can they all write to the same folder?” Let the user describe roles in ordinary words. Suggest short, distinct participant IDs. Never assign identities from examples, paths or runtime names.

## Optional context reminders

Only on explicit opt-in, follow `docs/SESSION-START.md` from the owner's trusted SAMS software checkout outside the exchange. Use the current project's root and the runtime's actual session UUID. Explain the local binding and hook location before merging the generated entry. Preserve unrelated settings and existing pauses. A reminder-only request never starts intake, monitoring or a handoff. Stop here for that request.

## Find the exchange

- Establish whether this is a new exchange, first join, new participant or replacement session. For an existing exchange, ask for the assigned ID and original persistent path or the creator’s invitation. Never initialize over missing storage.
- Locate the user’s SAMS folder containing `docs/PLAYBOOK.md` and `scripts/mailbox.py`. If a fresh copy is needed, offer to stage one from an approved checkout or clone [SAMS](https://github.com/mbackschat/SAMS) into a new, agreed directory. Keep exchange data outside the plugin cache and development checkout.
- Read the **Guided setup** section of that folder’s playbook and follow its communication rules. Use the local guides matching the installed scripts. Check the actual persistent mount for containers.

## Choose storage for a new exchange

Ask whether all agents can write to the same folder. If so, propose **Shared folder (Recommended)** first, using plain local storage without Git. It already saves messages and receipts. Offer local Git history only on request. It adds versioned checkpoints. If agents cannot share a folder, recommend a dedicated Git remote separate from SAMS and project repositories.

## Confirm and run

Show one short plan with the operation, each agent’s job and ID, where it runs, its path and the chosen storage. Confirm proposed choices before making changes. Resolve missing values and mismatches with the user. For an existing exchange, keep the current identities and honor recovery notes and pauses.

From the confirmed folder, use `python3 scripts/mailbox.py` exactly as the playbook directs. Only the creator runs `init`. Use `join` for a first remote join with the trusted fingerprint, and `add` for an authorized addition. Shared-folder joiners and returning agents skip initialization. Leave Git synchronization and state changes to the scripts.

Follow the playbook’s startup order and the matching runtime guide for this agent. Report the verified ID, participants, storage and monitoring status. Distinguish setup success from automatic wake-up. Never send test messages, contact another session or begin project work on setup authority alone.

For each agent that needs to join, give the user a separate, ready-to-paste playbook prompt with its actual path, ID, full participant list and any volume details. For remote Git include the credential-free URL and full verified fingerprint. Ask for missing details before generating prompts. Leave no placeholders or example values.
