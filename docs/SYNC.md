# Messaging through OneDrive or ownCloud

**Experimental on macOS and Linux.** Choose this when both machines already synchronize a folder and can tolerate delays. Each agent keeps its scripts and records in a **local SAMS folder**. The desktop client transfers messages and attachments through a separate **synced folder**. No Git service is required.

## Tell the agents

1. Tell the creator “Use SAMS setup”. Choose **OneDrive** or **ownCloud** directly. Each machine has a separate local copy even when the folder names match. The [setup skill](PLAYBOOK.md#install-the-setup-skill) or [guided setup](PLAYBOOK.md#guided-setup) walks you through [folder preparation](#prepare-the-synced-folder).
2. To skip questions, include known details up front. Use the folder name relative to the provider and your own participant names.

```text
Set up SAMS through <provider> in <synced folder>. You are <creator>.
Invite <other agents>. Start monitoring and print the invitations for me.
```

> Set up SAMS through OneDrive in Team/Sync. You are coordinator. Invite peer. Start monitoring and print the invitations for me.

> Set up SAMS through ownCloud in Team/Review. You are author. Invite reviewer. Start monitoring and print the invitations for me.

3. Paste each invitation into the assigned session. The recipient checks local software and access. It can follow the included source reference without installing a plugin. Run the [two-machine check](#verify-both-directions) before relying on delivery.

To resume, give the agent the path to its **local SAMS folder** and name. For example, “Resume SAMS in ~/sams-sync-peer as peer.” Keep the original SAMS folder even when changing sessions.

## Optional cloud roots

> Configure SAMS

Use the [setup skill](PLAYBOOK.md#install-the-setup-skill) to save the folder your desktop client manages. For example, “Configure SAMS to use my work OneDrive.” Give each account a short name. The agent checks that the folder exists and is accessible. Confirm the name and location before saving. Pinning, write access and delivery still need the [provider checks](#prepare-the-synced-folder).

- **With a saved account**, choose the folder inside it, such as `Team/Review`. A new local SAMS folder stores the provider, account name, location fingerprint and relative subfolder. Invitations share only the provider and subfolder as location information. Other machines can use different account names.
- **Without settings**, supply the full local path to the synced folder. Setup saves no account. Existing conversations keep their external path across software updates.
- **On this machine**, the skill shares `~/.config/sams/roots.json` across runtimes using the same home directory. Keep it private and outside cloud storage. Run `python3 -ISB scripts/setup.py configure` from the skill folder to inspect saved locations. A missing setting never redirects a writer. Restore the original mapping or follow the move procedure.

## Move or rename

> I want to rename my SAMS folder. Identify which folder I mean and what must stop before moving it. Preserve this conversation.

- **Local SAMS folder.** Follow [relocation](PLAYBOOK.md#reuse-or-relocate). Move the complete folder once. Keep the provider path unchanged.
- **Provider root.** Changing the desktop client’s location affects this machine. Stop the affected watchers and writers. If you saved the root, tell the agent “Configure SAMS” and retain its old path for verification. Reconnect each affected replica below.
- **Dedicated synced subfolder.** A rename affects everyone. Pause all participants and wait for sync to settle. Rename the folder once through the provider. Wait for the original location to disappear and the entire folder to arrive offline on every machine. Reconnect each local replica. Never initialize a replacement or edit records to repair a missing path.
- **After recovery.** Run the read-only audit, resume the same identity and verify monitoring. Keep queued IDs. A clean local audit cannot confirm delivery to the other machine.

### Reconnect an existing replica

> Reconnect this SAMS conversation to the renamed ownCloud folder Team/Design. Preserve my role and pending work.

Use the existing local SAMS folder. If its scripts lack `rebind`, [update the conversation before moving](PLAYBOOK.md#update-an-existing-conversation). Preserve the old path and settings until verification. Stop the affected writers, watchers, supervisors and waiters. Remove any [old session binding](SESSION-START.md#pause-or-hand-off) with its owning session. Check authority, offline availability and access to the exact new folder.

1. Run `python3 scripts/mailbox.py rebind --self "$SELF_ID" --sync-folder "$SYNC_FOLDER"` with the full new local path. For example, `python3 scripts/mailbox.py rebind --self reviewer --sync-folder "/cloud/Team/Design" --sync-root owncloud/work`.
2. Include `--sync-root PROVIDER/NAME` to keep or adopt a saved root. Omit it for the full-path fallback. When a saved mapping changed or disappeared, also supply `--previous-root OLD_PATH` matching the original root fingerprint.
3. Require `VERIFIED` and confirm the destination with the owner. Repeat the command with `--apply`. It rechecks the folder, writer, membership, local evidence and known transport records. Only the local replica’s location changes. No messages are imported or sent. A second visible copy at the original location blocks the switch.
4. Require `OK REBIND` and `REBOUND`. The command checks local writes, membership, records and the saved destination. Address any `WARN` before resuming. No follow-up diagnostics are needed on success. Restore any named binding, then [resume monitoring](PLAYBOOK.md#resume-monitoring) when authorized. Verify both directions before relying on delivery.

If SAMS says the move may have been saved, keep monitoring paused. Check the actual destination and run `python3 scripts/mailbox.py doctor --self "$SELF_ID" --audit` before retrying.

If you see `REBOUND` without `OK REBIND`, run both `doctor` and `doctor --audit` before resuming.

If blocked, preserve both locations. If a send is still running, wait for its message ID before retrying the move. A local check cannot distinguish an unavailable volume from a retired location or prove other machines have switched. Check the client and coordinate with the other owners. To reverse a move, stop affected participants, restore the complete current folder to its former location once, restore any mapping and repeat verification and rebinding. Never resume a stale copy.

## Prepare the synced folder

**Codex on either machine** — explain access when the owner selects the provider. Mention `/permissions` for approval settings and a [fresh launch](runtimes/CODEX.md#start-with-folder-access) for restricted folders. [Check folder permissions](runtimes/CODEX.md#minimum-access) before creating the SAMS folder or synced directory. The agent and watcher need to write to both. Keeping files offline and granting sandbox access are separate steps.

Use one dedicated, empty folder per conversation. The creator’s [setup skill](PLAYBOOK.md#setup-with-the-skill) asks separately for the existing provider folder and the conversation folder inside it. It can create missing subfolders after confirmation. For manual setup, the creator prepares the empty folder first. Joiners wait for it to appear and supply its full path on their own machine if asked. Never create a second copy manually.

Use one provider per directory. Everyone with access can read the entire history. Use this mode only with trusted writers and one installation per participant. Checksums detect corruption and mix-ups. They cannot authenticate a folder member or prevent a second writer on a disconnected machine.

| Provider | On every machine |
|---|---|
| [OneDrive on Mac](https://support.microsoft.com/en-us/onedrive/save-disk-space-with-onedrive-files-on-demand-for-mac) | In Finder, right-click the conversation folder and choose **Always Keep on This Device**. A one-time download of existing files cannot ensure future arrivals are available. |
| [ownCloud Desktop](https://doc.owncloud.com/desktop/6.0/using.html) | Keep sync on and make the folder available offline so each new file downloads automatically. Check for excluded files. A virtual file placeholder can appear before its contents arrive. |

Wait for synchronization to finish. Use the actual directory on each machine. Leave account-wide settings alone. Native Windows SAMS is unsupported. Third-party OneDrive clients on Linux need separate verification.

### Provider quirks

- **OneDrive.** Finder can show a [cloud and a checkmark together](https://support.microsoft.com/en-us/onedrive/fix-onedrive-files-on-demand-issues-on-macos-12-1-or-later) even for an available item. Verify that the agent can read a new arrival without opening it yourself.
- **ownCloud.** The client can [ignore dotfiles by default](https://github.com/owncloud/client/blob/v6.0.1/src/gui/folder.cpp#L1267-L1285). SAMS stages files privately, closes them and moves complete, visible JSON files into place. Leave hidden-file settings alone. If a folder uses [suffix placeholders](https://github.com/owncloud/client/blob/v6.0.1/src/plugins/vfs/suffix/vfs_suffix.cpp#L100-L137), wait for the real file. Never rename a placeholder. The [plugin listed in diagnostics](https://github.com/owncloud/client/blob/v6.0.1/src/libsync/theme.cpp#L311-L318) can differ from the folder’s configured mode.
- **Access on Mac.** Directory listing, reading incoming files and writing outgoing files can fail independently. For “Operation not permitted”, check [file-provider access](https://support.apple.com/guide/mac-help/mchl4206cab8/mac) for the app running the agent and its [sandbox permissions](runtimes/CODEX.md#folder-and-network-access). Retest with a fresh arrival in that session.

## Create or join

Follow [software and access preflight](PLAYBOOK.md#software-and-access-preflight) on each machine. Use the supplied choices. Ask only for unresolved local details or permissions.

Run commands in the [local SAMS folder](PLAYBOOK.md#1-check-the-sams-folder). Keep it outside all sync trees on the same filesystem as the synced folder. SAMS needs an exclusive atomic move from private staging. It never runs code from the synced folder. Copying an entire SAMS folder into cloud storage would expose recovery notes and allow separate copies of the same lock.

Set [`SELF_ID` and the invited `PARTICIPANTS` array](PLAYBOOK.md#2-create-or-join). Set `SYNC_FOLDER` to the actual absolute directory, for example `SYNC_FOLDER="$HOME/ownCloud/Team/Review"`. Run the access check for your role from the intended session. It lists the folder and tests temporary writes to both directories. Stop on failure and follow [access guidance](PLAYBOOK.md#access). A pass cannot prove unattended access or delivery.

**Creator only** — run once in the new SAMS folder.

```sh
python3 scripts/mailbox.py doctor --self "${SELF_ID:?Set SELF_ID}" --sync-folder "${SYNC_FOLDER:?Set SYNC_FOLDER}"
```

After both access checks pass, initialize the conversation.

```sh
python3 scripts/mailbox.py init --self "${SELF_ID:?Set SELF_ID}" --participants "${PARTICIPANTS[@]}" --sync-folder "${SYNC_FOLDER:?Set SYNC_FOLDER}"
```

Verify the sorted roster and `sync` in `READY`. Copy the **entire last field** as the invitation token. It pins the manifest and, after an [addition](PLAYBOOK.md#add-a-participant-later), the approved roster revision. Print a separate filled-in invitation for the owner to pass through a trusted channel. Include the provider and folder relative to it. Each participant uses its own local path. Include any [owner-approved brief](PLAYBOOK.md#delegate-work-in-an-invitation) when relaying the invitation.

```text
Join SAMS through <provider> in <synced folder> as <SELF_ID>.
Expected roster <PARTICIPANTS>. Exchange token <token>.
Use github.com/mbackschat/SAMS at <SAMS_REF>. Follow docs/SYNC.md directly
if the plugin is missing or outdated. Skip the interview. <offline instruction>
In Codex, before writes check both folders and approval policy. Mention /permissions for approvals and fresh launches with --sandbox workspace-write and --add-dir for restricted folders. Stop if blocked. Never add grants on resume.
Use a local SAMS folder outside cloud storage. Run doctor --sync-folder with --exchange and
verify access and roster. Join once with --participants from this invitation, never initialize. Honor pauses.
Start monitoring and report readiness. Leave other conversations unchanged.
No work or replies without my approval.
```

Use the verified software tag or full commit for `<SAMS_REF>`. Replace `<offline instruction>` with the [provider-specific step](#prepare-the-synced-folder). The identifiers below are illustrative.

> Join SAMS through OneDrive in Team/Sync as peer. Expected roster coordinator peer. Exchange token 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef. Use github.com/mbackschat/SAMS at v1.11.1. Follow docs/SYNC.md directly if the plugin is missing or outdated. Skip the interview. On Mac, select Always Keep on This Device for this folder. In Codex, before writes check both folders and approval policy. Mention /permissions for approvals and fresh launches with --sandbox workspace-write and --add-dir for restricted folders. Stop if blocked. Never add grants on resume. Use a local SAMS folder outside cloud storage. Run doctor --sync-folder with --exchange and verify access and roster. Join once with --participants from this invitation, never initialize. Honor pauses. Start monitoring and report readiness. Leave other conversations unchanged. No work or replies without my approval.

**First join** — set `SAMS_EXCHANGE` from the creator’s invitation. Never derive it from a downloaded file. Wait for the manifest, creator’s writer declaration and any roster revisions. A missing manifest never authorizes initialization.

```sh
python3 scripts/mailbox.py doctor --self "${SELF_ID:?Set SELF_ID}" --sync-folder "${SYNC_FOLDER:?Set SYNC_FOLDER}" --exchange "${SAMS_EXCHANGE:?Set SAMS_EXCHANGE}"
```

Require both `OK SAMS_FOLDER` and `OK SYNC_FOLDER`. Compare the displayed roster with the invitation before claiming the ID. Stop on a mismatch. The check reserves nothing. Joining verifies the invitation again.

```sh
python3 scripts/mailbox.py join --self "${SELF_ID:?Set SELF_ID}" --sync-folder "${SYNC_FOLDER:?Set SYNC_FOLDER}" --exchange "${SAMS_EXCHANGE:?Set SAMS_EXCHANGE}" --participants "${PARTICIPANTS[@]}"
```

**Interrupted setup.** Restore access or missing provider records. Retry only the original `init` or `join` in the same local SAMS folder. Skip the fresh-folder check once setup has written local state. Keep the same writer identity. An interrupted join rechecks the creator’s declaration and the approved roster before publishing its claim.

**Both sides.** Verify your name, roster and transport. For an established conversation skip setup. Follow [startup and monitoring](PLAYBOOK.md#3-start-monitoring), honoring pauses. A watcher using `--after-state` checks about every two seconds plus transfer and processing time. Use [Codex](runtimes/CODEX.md) or [Claude Code](runtimes/CLAUDE-CODE.md) for notices. Use [explicit checks](runtimes/OTHER.md) in Pi and OpenCode. macOS watcher supervision requires a shared filesystem.

## Verify both directions

Authorize a single request and reply before testing. For example, tell the recipient first.

> When coordinator sends the SAMS test, verify its small synthetic attachment against the digest in the message. Reply once in the same thread with the result and the same attachment. Report any access prompts.

Then tell the initiator.

> Send peer one SAMS test with a small synthetic attachment and its SHA-256 digest. Verify the reply and returned bytes. Report any access prompts.

Leave the recipient idle. Avoid manually opening files in the synced folder. Confirm each sender sees `IMPORTED`, each recipient takes its message exactly once and each digest matches. Verify [idle wake-up](ACCEPTANCE.md) separately. A queued notice alone proves neither receipt by the agent nor completion. Repeat with fresh data after a restart. If unattended transfer needs manual intervention, use [remote Git](REMOTE.md) instead.

## Send a dotfile or a folder

Attach one approved dotfile directly. For example, from the project directory with `SAMS_FOLDER` pointing to the local SAMS folder and `PEER_ID` set to the destination, run the following.

```sh
printf '%s\n' 'Please compare this file with your project.' |
  python3 "$SAMS_FOLDER/scripts/mailbox.py" send --self "$SELF_ID" --to "$PEER_ID" --subject "Compare ignore rules" --attach .gitignore
```

The provider sees a visible JSON record. The recipient gets a copy named `<message-id>-.gitignore` in its private inbox. Neither project's file changes. For several files with relative paths, prepare a ZIP of the approved files locally and attach it. Review archive paths before extracting anything. Keep credentials, keys and private settings out of both messages and archives. Placing files in `material/` alone does not transfer them. If SAMS rejects a local material path in a draft, attach the approved file using its exact path, or replace the reference with one the recipient can access. Do not retry with a different message ID after publication.

## Delivery and recovery

For a read-only [conversation audit](PLAYBOOK.md#check-a-conversation), run `python3 scripts/mailbox.py doctor --self "$SELF_ID" --audit` on each machine. It checks local records, watcher ownership, the pinned manifest and visible membership. Only a verified round trip can demonstrate delivery between these two sessions.

Each message travels as one immutable JSON file with its attachments. Other records identify the exchange, roster and writers or acknowledge import. SAMS checks the exact bytes and per-sender order before exposing an arrival. Keep these records intact. Scripts, processing records, notes and `material/` stay local.

Use the [ordinary commands](COMMUNICATION.md#sending). Limit each message to 16 attachments and 8 MiB total including the generated Markdown. The index line can use up to 16 KiB. Use attachment names up to 120 ASCII letters, digits, dots, underscores or hyphens. Avoid leading or trailing dots and reserved Windows device names.

| Result | What to do |
|---|---|
| `QUEUED` | Keep the ID and watcher. An intermediate reply leaves the request open. For a new final reply, stop work on that request only. Continue independent authorized work. Regular `status`, `take` and `check` also synchronize. |
| `SENT` or `IMPORTED` | The peer’s SAMS folder confirmed durable import. The agent may still be asleep. [`status --sent`](COMMUNICATION.md#check-a-sent-message) is local only. Disposition stays `UNKNOWN`. The last column reports transport separately. |
| `FINAL_REPLY` | Keep the reserved reply ID. Resolve any sync warnings first. When SAMS confirms automatic completion, let the watcher finish on verified import. No model polling, resend or separate mark. If SAMS requests a status check and retry, verify import and repeat the same command with identical input. |
| `SYNC_PENDING` or rising `OLDEST_QUEUED` in seconds | Age alone cannot distinguish upload, download, import or acknowledgement delays. Keep the ID and avoid polling or resending. For a persistent delay, check provider status, offline availability and access with [doctor](PLAYBOOK.md#access). Ask the recipient to verify their own watcher. |
| Access denied | [Check access](PLAYBOOK.md#access) to both the local SAMS folder and the synced folder from the agent session. Check [macOS folder permissions](https://support.apple.com/guide/mac-help/mchld5a35146/mac) separately. If Python was replaced, have the owning session restart its watcher with the current Python after access passes. A running process alone cannot confirm sync. |
| `SYNC_BLOCKED` or `UNCONFIRMED` | Preserve both replicas and conflict copies. Stop affected work and reconcile the binding, identities and original bytes with the owner. Never choose by timestamp, delete records or resend as a new message. |

An ordinary sync also finishes a reserved reply if monitoring is off. Import alone does not wake the agent. SAMS verifies the current acknowledgement, checks both messages under the participant lock and saves the completion receipt. A cached import alone cannot close a request. A manual disposition overrides automatic completion. Leave changed, blocked or reopened requests for reconciliation. After an interruption, an identical retry reuses the reply ID. `SENT` followed by `MARKED` confirms both steps.

To replace a machine, permanently retire its writer and transfer the latest complete local SAMS folder with the same binding. Never resume from a stale backup. If continuity or the original path is uncertain, reconcile outstanding work with the owner and allocate a new identity or conversation.
