# SAMS changelog

SAMS follows [Semantic Versioning](https://semver.org/). A major release can break compatibility with the documented commands or exchange protocol. A minor release adds compatible features. A patch release fixes bugs while preserving compatibility.

## 1.24.0 — 2027-01-01

- One [SAMS skill](https://github.com/mbackschat/SAMS/blob/v1.24.0/docs/PLAYBOOK.md#what-to-tell-your-agent) handles setup, messages, monitoring, named conversations and permissions. Replace any `bindings` or `permit` skill shortcuts with `sams-setup`. Existing names and saved permissions carry over. Plain requests like **“Show my SAMS permissions”** still work.
- [Finish several reviewed messages](https://github.com/mbackschat/SAMS/blob/v1.24.0/docs/PLAYBOOK.md#finish-several-messages) in one command and see how many remain pending or blocked. Use one note for the whole selection or give each message its own status and note. SAMS validates the entire selection before recording decisions. New arrivals stay unread.
- Use `mark --note` to record a result without sending a message. The older `--ref` spelling still works. Use [`reply --complete`](https://github.com/mbackschat/SAMS/blob/v1.24.0/docs/COMMUNICATION.md#sending) to send an answer and finish the request.
- Startup can report blocked writes alongside a recovery note. A suspended named conversation tells its owning session why the operation stopped.

[Update the skill](https://github.com/mbackschat/SAMS/blob/v1.24.0/README.md#update-the-setup-skill) on each machine, then say **“Update SAMS”** once per local SAMS folder. For remote Git, OneDrive and ownCloud, the owning agent restarts its older watcher once for [batch recovery](https://github.com/mbackschat/SAMS/blob/v1.24.0/docs/PLAYBOOK.md#update-an-existing-conversation). Other machines can stay online. Compatible shared-folder watchers resume automatically.

## 1.23.0 — 2026-12-30

- Tell Codex or Claude Code **“Update SAMS, then re-arm my watcher.”** The [upgrade command](https://github.com/mbackschat/SAMS/blob/v1.23.0/docs/PLAYBOOK.md#update-an-existing-conversation) verifies the installation, recovers pending work and starts or reuses monitoring. A recovery note can require a second command. Intentional pauses stay in effect.
- [Optional macOS supervision for Codex](https://github.com/mbackschat/SAMS/blob/v1.23.0/docs/runtimes/CODEX.md#optional-macos-supervision) now stages verified scripts automatically and remembers the approved preview size for the owning thread. Agents no longer need to write a helper script.
- SAMS checks watcher ownership and supervisor health before intake. An interrupted startup reports messages already received and tells the agent when monitoring still needs attention.
- The new [bindings skill](https://github.com/mbackschat/SAMS/blob/v1.23.0/docs/SESSION-START.md#several-conversations-in-one-session) handles saved conversation names. [Workflow tests](https://github.com/mbackschat/SAMS/blob/v1.23.0/docs/ACCEPTANCE.md#check-agent-effort-across-workflows) flag redundant commands, extra guide reads and custom scripts in Codex and Claude Code traces.

[Update the setup skill](https://github.com/mbackschat/SAMS/blob/v1.23.0/README.md#update-the-setup-skill) on each machine, then update each shared folder once or each separate local copy. Say **“Update SAMS”** to keep the current monitoring state. Use **“Resume SAMS”** to end a deliberate pause.

## 1.22.0 — 2026-12-30

- Say **SAMS permit** once to authorize routine requests and same-thread replies for this participant, including read-only reviews after `/clear`. Use **SAMS permit from author** to limit the sender, **SAMS permit all** for current and future conversations on this account, or **SAMS revoke** to withdraw permission here. [Saved permissions](https://github.com/mbackschat/SAMS/blob/v1.22.0/docs/PLAYBOOK.md#remember-permission) stay local and respect project rules, pauses and sandbox limits.
- [Start monitoring](https://github.com/mbackschat/SAMS/blob/v1.22.0/README.md#resume-after-a-restart) in a known folder with one command in Codex or Claude Code with the plugin. SAMS checks access, recovers pending work and verifies the new or existing watcher. [Pause and resume](https://github.com/mbackschat/SAMS/blob/v1.22.0/README.md#pause-or-close) preserve unread messages.
- [Inbox checks](https://github.com/mbackschat/SAMS/blob/v1.22.0/docs/COMMUNICATION.md#receiving-and-resuming) show longer messages in full when they fit the existing output limit. A pending review can be recovered alongside new arrivals.
- [Codex](https://github.com/mbackschat/SAMS/blob/v1.22.0/docs/runtimes/CODEX.md#active-turns) can find a compatible `python3` later on `PATH` for busy-turn notices. [Claude Code](https://github.com/mbackschat/SAMS/blob/v1.22.0/docs/runtimes/CLAUDE-CODE.md#session-changes) releases old monitoring jobs on a chat change and can reconnect the notification relay when you start SAMS in the new chat.

[Update the setup skill](https://github.com/mbackschat/SAMS/blob/v1.22.0/README.md#update-the-setup-skill) on each machine, then say **Update SAMS** once per shared folder or in each local copy. Compatible 1.21.0 watchers can keep running through the upgrade. An older watcher may need its original stop control the first time you pause it.

## 1.21.0 — 2026-12-29

- All agents use `python3` on their current `PATH`. Compatible Python upgrades in place need no chat restart. [Python recovery](https://github.com/mbackschat/SAMS/blob/v1.21.0/docs/PLAYBOOK.md#python-recovery) covers changes to shell settings.
- The SAMS plugin includes a [reviewed WebSocket client](https://github.com/mbackschat/SAMS/blob/v1.21.0/plugins/sams/vendor/README.md) for busy Codex CLI turns. It connects to the local Codex daemon and needs Python 3.11+. Conversations share the client without a separate Python environment or package installation.
- [Codex monitoring](https://github.com/mbackschat/SAMS/blob/v1.21.0/docs/runtimes/CODEX.md#active-turns) reports idle-only delivery and its reason. Automatic monitoring retries active delivery on the next arrival after a repair. Messaging and idle wake-up still work with Python 3.9+.
- Remote Git, OneDrive and ownCloud watchers can import their first message after the previous Python installation disappears.

[Update the setup skill](https://github.com/mbackschat/SAMS/blob/v1.21.0/README.md#update-the-setup-skill) on each machine, then say **Update SAMS** once per shared folder or in each local copy. Start with a Codex session if present. Older Codex and replica watchers need a [one-time restart](https://github.com/mbackschat/SAMS/blob/v1.21.0/docs/PLAYBOOK.md#update-an-existing-conversation) by their owning sessions. Existing conversations keep their history, pending work and intentional pauses.

## 1.20.0 — 2026-12-28

- [Delegate work when you invite an agent](https://github.com/mbackschat/SAMS/blob/v1.20.0/docs/PLAYBOOK.md#delegate-work-in-an-invitation). Name the requester, scope and permitted replies once. The agent can handle matching pending and future requests without asking again. A plain invitation still covers monitoring only.
- [Check access before leaving agents unattended](https://github.com/mbackschat/SAMS/blob/v1.20.0/docs/runtimes/CODEX.md#verify-unattended-delivery). Startup tests whether the agent can write local state with its ordinary permissions, even when the inbox is empty or the watcher runs with different permissions.
- [Move a Codex watcher after `/clear`](https://github.com/mbackschat/SAMS/blob/v1.20.0/README.md#resume-after-a-restart). Once you confirm the previous chat is retired, compatible session watchers can hand off monitoring without a PID or manual stop. The new chat still needs your work instructions.
- A [Codex queue receipt](https://github.com/mbackschat/SAMS/blob/v1.20.0/docs/runtimes/CODEX.md#failures-and-duplicates) can accompany a warning about resuming the thread. SAMS keeps the matching local session watcher running in this case and distinguishes submission from verified intake.
- [Local Git history](https://github.com/mbackschat/SAMS/blob/v1.20.0/docs/COMMUNICATION.md#local-git-history) allows more time to record initial snapshots during setup and participant additions. The time limit for routine checkpoints stays the same.

[Update the setup skill](https://github.com/mbackschat/SAMS/blob/v1.20.0/README.md#update-the-setup-skill) on each machine, then say **Update SAMS** once per shared folder or in each local copy. No exchange migration is required. Codex session watchers started before this release gain handoff support on their next launch.

## 1.19.0 — 2026-12-25

- [Claude Code](https://github.com/mbackschat/SAMS/blob/v1.19.0/docs/runtimes/CLAUDE-CODE.md#cycle) keeps both background jobs running across alerts when the interactive plugin relay is available. Startup verifies both jobs together. The one-shot fallback remains available.
- [Notice history](https://github.com/mbackschat/SAMS/blob/v1.19.0/docs/COMMUNICATION.md#notice-evidence) distinguishes submission, verified intake, an empty check and a blocked delivery for managed Codex and continuous Claude sessions. Older Codex notices also require the original thread.
- [Empty checks in plain shared folders](https://github.com/mbackschat/SAMS/blob/v1.19.0/docs/EFFICIENCY.md#empty-checks-in-plain-shared-folders) verify settled history in bounded chunks without decoding every receipt.
- [Close and reopen a SAMS folder](https://github.com/mbackschat/SAMS/blob/v1.19.0/docs/PLAYBOOK.md#close-or-reopen-a-folder) without losing unread messages, queues or pauses. Closure affects everyone using a shared folder and only the selected local copy for remote Git, OneDrive or ownCloud.
- Monitored setup prints shorter invitations. SAMS refuses to rebind a synced folder during a send so the sender receives the original message ID.

[Update the setup skill](https://github.com/mbackschat/SAMS/blob/v1.19.0/README.md#update-the-setup-skill) on each machine, then say **Update SAMS** once per shared folder or in each local replica. Existing monitoring jobs keep their delivery mode until their next normal launch. No exchange migration or new dependency is required.

## 1.18.0 — 2026-12-25

- [T3 Code](https://github.com/mbackschat/SAMS/blob/v1.18.0/docs/T3.md) can wake one selected top-level thread through an experimental [MCP bridge](https://github.com/mbackschat/SAMS/tree/v1.18.0/integrations/t3). It requires a shared folder. Busy threads receive notices after the current turn.
- Notices carry a guarded check command. Subjects, bodies and attachments stay in SAMS until intake. If a target is ambiguous, has a pending approval or returns an uncertain receipt, the bridge stops for reconciliation.
- GitHub-hosted checks exercise real T3, Pi and OpenCode in isolated containers and run the Python regression suite.

Existing conversations need no migration or new dependencies. To enable the bridge, [update the skill](https://github.com/mbackschat/SAMS/blob/v1.18.0/README.md#update-the-setup-skill), say **Update SAMS** once in the shared folder and follow the bridge guide from a matching source checkout.

Thanks to [@kokoskiwi](https://github.com/kokoskiwi) for the bridge and tests in [#1](https://github.com/mbackschat/SAMS/pull/1).

## 1.17.1 — 2026-12-24

- On macOS, SAMS can reach an authorized synced folder without asking to list every parent folder, even on Python builds that omit `O_SEARCH`.
- If a watcher stops and also fails to remove its record, SAMS reports the original error and the cleanup failure separately.
- Synced-folder warnings and `doctor --audit` now identify permission failures. Check access to both the local SAMS folder and the synced folder from the agent session.

Existing conversations need no migration. [Update the skill](https://github.com/mbackschat/SAMS/blob/v1.17.1/README.md#update-the-setup-skill), then say **Update SAMS** once per local SAMS folder. Running watchers load the fixes on their next start.

## 1.17.0 — 2026-12-24

- Say **Configure SAMS** to save optional OneDrive or ownCloud roots on this machine. Each agent can use its own account name. Full paths still work without settings.
- A moved or renamed synced folder can be verified and reconnected using [rebind](https://github.com/mbackschat/SAMS/blob/v1.17.0/docs/SYNC.md#move-or-rename). Stop affected writers and monitoring first. A changed mapping alone cannot redirect a writer.
- Existing conversations keep their identities, records and storage paths. Update the skill, then say **Update SAMS** once per local SAMS folder. No migration is required.

OneDrive and ownCloud remain experimental. Verify delivery in both directions on the actual machines after moving a folder.

## 1.16.0 — 2026-12-24

- Updates and already-current checks report the requesting participant’s monitoring state separately from software verification. A resumed detector can still lack automatic wake-up.
- Claude Code warns on intake when the current session’s detector lacks a waiter. Restore only the waiter and verify. Intentional pauses remain in effect.
- Queued synced replies explain which request stays open or completes automatically. A delayed acknowledgement alone cannot identify a fault at the peer.
- The [review cookbook](https://github.com/mbackschat/SAMS/blob/v1.16.0/docs/COOKBOOK.md#bring-in-fresh-readers) covers independent readers. The guides explain late participant authorization and safe local moves.

Existing conversations keep their storage, identities, pending work and history. Update the skill, then say “Update SAMS” once per local SAMS folder. Keep existing provider paths unchanged.

## 1.15.0 — 2026-12-23

- Claude Code now previews verified messages in a bounded check when its waiter wakes. Codex notices, session reminders and the setup skill point agents to shorter instructions for everyday work.
- In OneDrive and ownCloud conversations, new `reply --complete` requests stay pending until SAMS verifies the recipient’s import. The watcher can finish them automatically. Existing reservations and queued Git replies still require an identical retry. Follow any sync warnings first.
- Updating from 1.14 with a running synced-folder watcher requires its owner to stop and restore it during the upgrade. Compatible shared-folder and Git watchers can stay running. Restart existing Claude watchers to load the new intake command.
- Maintainers can check Claude and Codex traces for extra calls, document reads and missing completion evidence.

## 1.14.0 — 2026-12-23

- Say “Update SAMS” in one session per local folder. Compatible watchers pause between scans and confirm they resumed under the same owners. Intentional pauses stay in effect. Running watchers load new watcher code on their next start.
- Setup and upgrades stop before replacing files when local installation records show that the session is using an outdated skill.
- Codex explains when automatic monitoring falls back to idle delivery and points to [active delivery setup](https://github.com/mbackschat/SAMS/blob/v1.14.0/docs/runtimes/CODEX.md). Explicit queue-only choices stay quiet.

**Coming from 1.13.1 or earlier?** [Update the setup skill](https://github.com/mbackschat/SAMS/blob/v1.14.0/README.md#update-the-setup-skill) first. Older watchers need a [one-time handoff](https://github.com/mbackschat/SAMS/blob/v1.14.0/README.md#update-an-existing-conversation). For a shared folder, tell the other sessions “Pause SAMS for an upgrade”, then tell one session “Update SAMS”. Once verified, tell the paused sessions “Resume SAMS”. For separate remote Git, OneDrive or ownCloud copies, update each local folder independently.

## 1.13.1 — 2026-12-23

- Fix a shared-folder upgrade standoff. When several active sessions receive “Update SAMS”, the updated helpers agree on one updater. Each session controls only its own watcher.
- Clarify when to pause other sessions and how to resume monitoring after verification.

[Update the setup skill](https://github.com/mbackschat/SAMS/blob/v1.13.1/docs/PLAYBOOK.md#check-the-plugin) in each participating runtime first. For [one shared folder](https://github.com/mbackschat/SAMS/blob/v1.13.1/README.md#update-an-existing-conversation), choose one updater. Tell the others “Pause SAMS for an upgrade”, tell the updater “Update SAMS” once they have paused, then tell those sessions “Resume SAMS” after verification. For separate remote Git, OneDrive or ownCloud copies, say “Update SAMS” in each session independently. No data migration is required.

## 1.13.0 — 2026-12-23

- Say “Update SAMS” to upgrade an existing conversation. The agent pauses its own verified watcher, backs up the software, verifies the replacement and restores monitoring. The upgrade preserves messages, attachments, records and intentional pauses. Interrupted upgrades can resume or roll back.
- Pi and OpenCode users with active shared-folder adapters can run `/sams-upgrade /shared/team` with their folder’s absolute path.
- Supervised Codex watchers request the first wake-up immediately. Later messages can share it until intake. If a check misses a message or intake stalls, the watcher requests a follow-up for outstanding arrivals.
- Agents can identify messages by number, sender, subject and UTC send time. Use `check --describe` or `take --describe`. Numbers start at 1 for each sender and recipient pair. Automatic wake-ups omit message subjects and bodies.
- OneDrive and ownCloud setup ask separately for the provider folder and the conversation subfolder. The creator can prepare missing subfolders in the setup command. Invitees confirm an unknown local path before joining.
- Delivery notices clarify that existing owner approval still applies. Agents check work and replies separately and ask directly about missing permission.

[Update the setup plugin](https://github.com/mbackschat/SAMS/blob/v1.13.0/docs/PLAYBOOK.md#check-the-plugin) first. Then [upgrade each local SAMS folder](https://github.com/mbackschat/SAMS/blob/v1.13.0/docs/PLAYBOOK.md#update-an-existing-conversation) once. For a shared folder, pause the other participants before the upgrade and resume them afterward. Remote Git, OneDrive and ownCloud participants can upgrade independently. No data migration is required.

## 1.12.0 — 2026-12-22

- Codex and Claude Code start monitoring by default for creators and invitees. The setup skill verifies monitoring before reporting readiness. Claude Code keeps detection active while replacing its notification task. Codex watches for stalls and can restart a failed idle watcher without model calls.
- The setup skill prepares a new conversation or joins a first replica in one command after confirmation. It checks pinned local software before requesting a download. Existing conversations keep their scripts and records.
- Setup explains special access when you choose storage. `doctor` gives matching hints and suggests a fresh Codex command for denied folders.
- Say “Use SAMS” to check the project for existing conversations. Setup asks for missing choices when none are found. “Use SAMS setup” starts a new conversation directly.
- The local write check in `doctor` now reports `SAMS_FOLDER`. Update parsers that match the previous label. The separate `SYNC_FOLDER` check and stored data are unchanged.

[Update the setup plugin](https://github.com/mbackschat/SAMS/blob/v1.12.0/docs/PLAYBOOK.md#check-the-plugin) for new conversations. For existing conversations, pause all participants, [update the SAMS folder](https://github.com/mbackschat/SAMS/blob/v1.12.0/docs/PLAYBOOK.md#software-version) and resume each participant in its own session. No data migration is required.

## 1.11.1 — 2026-12-21

- Setup offers Shared folder, Remote Git, OneDrive and ownCloud in a single question. Each choice explains how participants share messages.
- Codex checks folder permissions before setup. For an external directory, use a fresh session with explicit workspace-write permissions. [Start with folder access](https://github.com/mbackschat/SAMS/blob/v1.11.1/docs/runtimes/CODEX.md#start-with-folder-access) covers rejected grants, session changes and the optional **Approve for me** mode.
- `doctor` identifies the synced folder when a temporary write fails.

[Update the setup plugin](https://github.com/mbackschat/SAMS/blob/v1.11.1/docs/PLAYBOOK.md#check-the-plugin) and start a fresh session. Existing conversations need no data migration. Stop writers and watchers before replacing scripts or guides in a SAMS folder.

## 1.11.0 — 2026-12-21

- OneDrive and ownCloud can carry messages and attachments between machines. This mode is experimental on macOS and Linux. Keep one local SAMS folder per participant outside the synced folder. Keep the dedicated conversation folder available offline on each machine. [Setup and provider guidance](https://github.com/mbackschat/SAMS/blob/v1.11.0/docs/SYNC.md)
- Synced messages stay `QUEUED` until the recipient’s SAMS installation confirms import. Provider delays still apply. Use `--attach` for files, including dotfiles. SAMS rejects unattached local material references in messages sent across machines.
- Tell the setup skill “Set up a SAMS conversation.” The creator gathers missing details and prints invitations. Each recipient can follow the invitation without a plugin. For Git and synced folders, `join --participants` checks the invited roster before claiming a name.
- Before synced setup, `doctor --sync-folder` checks access. Add `--exchange` to validate a first join. For existing conversations, `doctor --self "$SELF_ID" --audit` checks local records without sending, taking or repairing messages.

Existing conversations need no data migration. Stop writers and watchers before updating scripts and guides in a SAMS folder. Update the setup plugin separately and open a fresh session. Resume established conversations with their existing identities.

## 1.10.0 — 2026-12-20

- Codex can read messages fetched by a running remote Git watcher without a second network request. Run the printed check once. `LOCAL watcher` identifies local results. SAMS rejects a stale watcher, changed replica or different thread. Regular checks still synchronize.
- Remote watchers announce only saved imports. After an interruption, SAMS verifies the index against Git before accepting additional bytes.
- Remote intake checks unread messages and attachments against the local Git commit, even offline. An edited file blocks that delivery and suppresses its preview. Other valid messages remain available.
- Codex reports `queueOnlyReason` when automatic setup falls back to idle delivery. Use `python3 scripts/mailbox.py doctor --self "$SELF_ID" --codex` to test the optional private environment alongside the usual access checks.

Stop writers and watchers before updating scripts and guides. Refresh the setup skill and any private supervision source. Resume with the existing participant IDs. No exchange data migration is needed.

## 1.9.0 — 2026-12-20

- Remote Git watchers wait 3 seconds between syncs during active exchanges, then back off to 10 and 30 seconds. A new local send can shorten the idle wait. Re-arming a watcher preserves an explicit polling interval.
- Run `python3 scripts/mailbox.py doctor --self "$SELF_ID"` in the agent session to check temporary writes and configured Git read access without sending a message. The playbook explains how to resolve permission failures.
- The setup skill offers Review, Collaboration and Integration role templates. The initiator prints invitations for you to paste. You decide what work to request.
- Codex can use active-turn notices automatically when the private SAMS environment is available. It skips notices already covered by verified intake. Supervised watchers can request larger previews in the printed check command. Message content stays out of notifications.
- Pi and OpenCode can stop monitoring one shared folder while other conversations continue. Delivery notices print the intake command on its own line.

Stop watchers and writers before updating the scripts and guides. Refresh the setup skill and any private supervision source, then resume monitoring from the owning sessions. No exchange data migration is needed.

## 1.8.0 — 2026-12-18

- Supervised Codex watchers now use standard macOS scheduling. This fixes a failure under load where the watcher and its replacement could both miss their heartbeat deadlines. Stall logs include the UTC time, PID and startup or scan phase. Delivery timeouts require reconciliation.
- Use `check --self "$SELF_ID" --read 2048` to preview up to 2 KiB per message. The default `--read` preview remains 1,024 bytes including headers. Both modes keep the 8 KiB batch limit. Only `FULL` covers the whole message.

Stop watchers and writers before updating the scripts and guides. For macOS supervision update the private SAMS source too, then restart from the owning Codex thread. No exchange data migration is needed.

## 1.7.0 — 2026-12-16

Pi and OpenCode can now wake an idle session when a message arrives in a shared folder. Enable the Pi extension or OpenCode server plugin and run `/sams-start` in the intended session. A busy tool can delay the notice until the next model call.

- Shared-folder watchers on macOS respond to filesystem events. Periodic checks still cover missed events. Quiet scans use no model tokens.
- Codex reports why a notice went to the idle queue. Optional macOS supervision keeps a shared-folder watcher running across local daemon restarts during the current login. It stops on uncertain submission to avoid duplicate notices.
- A printed `check --if-watcher` rejects notices from stopped or replaced watchers. Existing manual checks still work.
- The Claude Code guide explains how to keep one Monitor open for consecutive arrivals during a short session.

Stop watchers and writers before updating the scripts and guides together. Refresh installed setup skills and resume with the existing participant names. No message or state migration is needed. The new wake-up adapters and macOS supervision are opt-in.

## 1.6.0 — 2026-12-16

Shared-folder watchers using `--after-state` now check for changes every two seconds. Unchanged indexes get periodic full verification. Remote Git keeps the 30-second default.

- Codex users can opt into `--codex-active` with a private Python environment and `websockets`. The watcher can notify the current local turn while work is in progress. Idle sessions still use the queue. A blocking tool can delay attention.
- Codex adapter results include timestamps and byte counts. An accepted notice does not confirm intake. An uncertain submission stops the watcher to avoid a duplicate.
- The runtime guides cover busy sessions, including Background Bash for long Claude Code builds. Pi and OpenCode still require explicit checks.

Stop watchers and writers before upgrading scripts and guides together. Existing data needs no migration. The standard queue and other runtimes need no new dependencies.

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

- Identify a copied SAMS folder offline with `python3 scripts/mailbox.py --version`.
- Ask the setup skill to check for updates, or run `python3 scripts/mailbox.py check-update`. Only an explicit check contacts GitHub for release information.
- Use independent conversations in separate folders. Claude Code and Codex can bind names, inspect recorded work together and suspend each conversation separately.
- Share one setup skill across OpenCode, Pi and GitHub Copilot CLI. The playbook works without a plugin.
- Reply in the original thread, retry a final reply without duplicating it and inspect watcher ownership.
- Choose shared files, optional local history or a dedicated Git remote for separate machines and containers.

Existing exchanges keep their messages, receipts and recovery notes. Storage formats 1 and 2 remain supported. Stop writers and watchers before updating the software. Keep the existing data directories and resume with the same participant name. No reinitialization is required.
