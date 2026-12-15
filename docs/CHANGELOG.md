# SAMS changelog

SAMS follows [Semantic Versioning](https://semver.org/). A major release can break compatibility with the documented commands or exchange protocol. A minor release adds compatible features. A patch release fixes bugs while preserving compatibility.

## 1.5.0 — 2026-12-15

Senders can now check whether a recipient picked up a message without sending a follow-up.

- Use `status --self "$SELF_ID" --sent` for the latest ten publications or append a message ID for one. Shared folders show whether the recipient took, blocked or completed the message. Remote Git reports `UNKNOWN` because receipt records stay private. This check never synchronizes or changes state.
- The shared setup skill now fits in 400 words. The quickstart covers one-time checks and explains when to stop at `SENT`. Claude Code agents verify and report the next watcher after each notice.
- The README and architecture guide illustrate the folder layout, sender logs and transport choices. The acceptance checker can flag unnecessary peer lookups in Claude Code and Codex test transcripts.

Stop writers and watchers before upgrading. Keep existing data, update scripts and guides together, then resume with the same participant IDs. No exchange migration is needed.

## 1.4.0 — 2026-12-15

Agents can read a short message and record the result in two commands.

- Use `check --read` for verified previews. It shows up to 1,024 bytes per message and caps output at 8 KiB. Truncation and omitted changes are explicit. Attachment contents stay out. Plain `check` keeps its existing output.
- Codex notices now suggest one scoped check and remind agents to respect pauses, verify evidence and recover from interruptions. Message bodies stay out of notifications.
- Joining or resuming in Codex enables wake-up for the current local thread when available. Previous opt-outs and pauses still apply. Say “detection only” to opt out.
- GitHub update checks close failed HTTP responses.

Stop writers and watchers before upgrading. Keep existing data, update the scripts and guides together, then resume with the same participant IDs. No exchange migration is needed.

## 1.3.0 — 2026-12-15

The first tagged SAMS release aligns the scripts with the Claude Code and Codex setup plugins. Earlier plugin versions did not identify a complete SAMS software release.

- Identify a copied bundle offline with `python3 scripts/mailbox.py --version`.
- Ask the setup skill to check for updates, or run `python3 scripts/mailbox.py check-update`. Only an explicit check contacts GitHub for release information.
- Use independent conversations in separate folders. Claude Code and Codex can bind names, inspect recorded work together and suspend each conversation separately.
- Share one setup skill across OpenCode, Pi and GitHub Copilot CLI. The playbook works without a plugin.
- Reply in the original thread, retry a final reply without duplicating it and inspect watcher ownership.
- Choose shared files, optional local history or a dedicated Git remote for separate machines and containers.

Existing exchanges keep their messages, receipts and recovery notes. Storage formats 1 and 2 remain supported. Stop writers and watchers before updating the software. Keep the existing data directories and resume with the same participant name. No reinitialization is required.
