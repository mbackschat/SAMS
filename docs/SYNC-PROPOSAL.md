# Proposal for messaging through ownCloud and OneDrive

**Proposed, unavailable in the SAMS CLI.** Let each conversation use a dedicated directory inside an existing desktop sync folder. Each participant runs the ordinary SAMS commands from its own persistent local bundle. The [transport specification](SYNC-SPEC.md) defines delivery and recovery. The [two-machine experiment](SYNC-PROBE.md) tests the prerequisite file transfers.

## When to choose this

Choose this mode when people already share an approved cloud folder and can tolerate delays while a client is offline or paused. Keep [shared folders](PLAYBOOK.md#shared-folder-setup) for agents with access to the same filesystem. Prefer [remote Git](REMOTE.md) when a sender needs independent confirmation from the server while the recipient is offline.

A user could ask “Create a review conversation in the synced folder Team/Review. I’m the author. Give me the invitation for the reviewer.” Each agent selects its own local path to that shared directory. Other conversations keep their own locations, identities and transports.

## What travels

```text
Local bundle A           Replicated directory           Local bundle B
durable outbox  ─────►  message with attachments  ─────► verified local inbox
confirmation    ◄─────  import acknowledgement    ◄───── durable import
```

The existing client moves ordinary files between replicas. SAMS can see a local write long before anyone else can read it. Only a matching acknowledgement confirms import. The recipient’s agent may still be asleep. No acknowledgement proves task completion.

Copying a live bundle would let a log overtake its attachments and expose private recovery notes. A log arriving first can cause [intake](../scripts/mailbox_entries.py) to record a blocked message. Filesystem locks cannot coordinate separate copies. Keep every live bundle and Git repository outside the sync tree.

## Feasibility

| Target | Constraint to verify |
|---|---|
| ownCloud | [Desktop 6](https://doc.owncloud.com/desktop/6.0/) supports Classic and Infinite Scale. Check the server edition before changing client versions. On macOS, the [6.0.1 diagnostics](https://github.com/owncloud/client/blob/v6.0.1/src/libsync/theme.cpp#L315-L318) report plugin availability. [Folder configuration](https://github.com/owncloud/client/blob/v6.0.1/src/gui/folder.cpp#L1267-L1285) determines whether suffix placeholders are active and defaults to ignoring hidden files. |
| OneDrive | Test new arrivals on [Mac](https://support.microsoft.com/en-us/onedrive/save-disk-space-with-onedrive-files-on-demand-for-mac) and [Windows](https://support.microsoft.com/en-us/onedrive/save-disk-space-with-onedrive-files-on-demand-for-windows) with “Always keep on this device” enabled for the conversation folder. [Microsoft’s desktop platforms](https://support.microsoft.com/en-us/onedrive/onedrive-system-requirements) exclude Linux. A specific third-party Linux client would need separate qualification and organizational approval. |
| SAMS | macOS, Windows and Linux are targets. The current [store](../scripts/mailbox_store.py) and [watcher](../scripts/watch_inbox.py) use Unix locking. Native Windows requires independent verification of locking, durable replacement, filenames, process ownership and watcher recovery. A portable file probe alone cannot establish this. |

Recommend full local availability for just the conversation directory. Avoid changing account-wide settings. Even pinned folders can be incomplete during transfer. An organization can also block types or sharing. Use a single provider per directory and verify who can read its history.

## Check access before relying on sync

- Pin the dedicated conversation folder on each machine where the provider supports it. Verify the [contents of a new arrival](SYNC-PROBE.md) before anyone opens it manually.
- Test directory listing, reading a new file and creating a temporary file separately in the receiving agent’s session. Repeat after a restart. A visible filename or a successful write proves little about incoming files.
- Check the provider’s web view to distinguish missing uploads from local download or access problems. Preserve unconfirmed files for recovery.
- Verify both directions with the intended agents. Measure propagation separately from watcher detection and agent response. Use [remote Git](REMOTE.md) across machines until the provider and platform meet the [acceptance criteria](SYNC-SPEC.md#acceptance).

## Decision criteria

- **Required** — Preserve offline sends, message identity, per-route order and local recovery. Keep existing Git and shared-folder behavior. Use the same portable file contract for both providers.
- **Optional** — Use native file events to reduce detection latency. Periodic reconciliation must work alone. Offer a disposable connectivity check if it helps diagnose real client failures.
- **Excluded** — Provider credentials, direct cloud APIs, mandatory plugins, automatic sharing, shared live state, deletion-based confirmation and guaranteed delivery times. A direct API or [rclone](https://rclone.org/) could support other environments at the cost of another credential and transfer path.
- **Go/no-go** — Require the [failure cases](SYNC-SPEC.md#acceptance) on each claimed client and OS. Keep unsupported combinations explicit. A client that systematically excludes messages or needs manual downloads fails unattended delivery.
