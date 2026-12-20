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

## Two-Mac trial

**Keep using [remote Git](REMOTE.md) across machines.** On 2026-12-20 two existing Codex sessions on macOS 27.3 passed local write checks and coordinated through Git. The [file trials](SYNC-PROBE.md#evidence) used prepared files moved atomically into place.

| Provider and desktop versions | Observed result |
|---|---|
| ownCloud 6.0.1 and 5.3.2 | All four files verified without intervention. The sample and reply took 59.86 seconds together after the handshake. An earlier direct write needed manual intervention. Both file age and publication method changed, so the improvement cannot be attributed to either alone. |
| OneDrive 26.213 and 26.228, online-only greeting | The receiver saw the greeting as an online-only file. The probe reported `errno 1` and timed out after 600 seconds without verifying its bytes. The first probe could not identify which operation failed. |
| Same OneDrive clients, [folder pinned on both Macs](SYNC-PROBE.md#onedrive-on-mac-and-windows) | The sender reported the new 47-byte greeting uploaded. The peer read its metadata and saw `dataless` clear. File access still failed with `errno 1` despite command approval. Both probes timed out after 600 seconds before any sample transfer. |
| Same pinned folder after the [Finder and Terminal checks](#finder-and-terminal-on-the-receiving-mac) | A new trial verified all four files without manual downloads. The peer reported `REPLIED` and the coordinator reported `PASS`. The two 64 KiB payloads took 9.17 seconds together after the handshake. |

After the timeout, Terminal read the pinned greeting with `cat`. The original Codex session then read it with `cat` and Python 3.15.3 without additional approval. Python used the same binary open and 48-byte read as the probe and returned all 47 bytes. The failed probe did not record its interpreter. Timing, process, prior access and approval context differed, so the earlier denial remains unexplained. No fresh Codex session participated on the receiving Mac.

On the sending Mac, both Unicode normalizations (NFC and NFD) of the localized folder name identified the same file. The probe verified identical bytes through both paths. This check covers the sender only.

### Concurrent OneDrive reads

For a new greeting under the same pinned folder, two Python 3.15.3 processes on the receiver started waiting before publication. One ran in the normal Codex sandbox and the other with scoped approval. Both saw the same file metadata and reported `errno 1` during file access. Neither verified the contents within its 600-second deadline. No one opened the file manually.

Both readers saw `dataless` clear about 60 seconds after the first denial. Access still failed at their deadlines, 474 and 477 seconds later. Scoped approval made no observable difference. The flag change alone cannot establish when the bytes became readable or which layer denied access.

After both readers exited, a new Python 3.15.3 process in the same Codex session tried once under normal sandbox permissions. It read zero bytes and returned `PermissionError` (`errno 1`). Terminal had not opened this greeting. Restarting Python alone did not restore access. The earlier greeting was readable after a Terminal read, but the two files had different access histories.

A single sandboxed Python process then compared both greetings. Both reported the same owner, mode `0700` and flags `0x40`, with `dataless` clear. The older file opened and returned 47 bytes. The newer file failed at `open` with `errno 1`, before any read. The difference is specific to the files or their paths in this comparison. It does not establish that opening the older file in Terminal granted access.

The same terminal session could read the older greeting but received `Operation not permitted` for the newer one. Listing the parent directory also failed. Explicit paths let `ls -ldeO@` inspect both files. Only the readable greeting listed `com.apple.macl`, an attribute associated with [per-file access through user intent](https://eclecticlight.co/2026/04/21/the-macl-extended-attribute/). This points to a possible file-specific grant. It does not identify which app has access or explain the denial conclusively. Check [file-provider permissions](https://support.apple.com/guide/mac-help/mchl4206cab8/mac) before changing settings.

### Finder and Terminal on the receiving Mac

After a Finder drag into Terminal, the newer greeting became readable by exact path. Listing the pinned parent and the trial subdirectory still failed with `Operation not permitted`, even though System Settings indicated that Terminal already had access to the parent.

After the owner dragged the pinned parent into Terminal, a new Terminal window could list both directories and read the greeting using the same typed paths that had failed earlier. [Apple describes how drag and drop can grant access to selected items](https://developer.apple.com/videos/play/wwdc2019/701/?time=1460). This observation covers existing files in Terminal. Test the agent separately and repeat with a fresh arrival before relying on unattended access.

The existing Codex session then listed both directories and read the same greeting under normal sandbox permissions. The sender published a new 47-byte greeting in a new subdirectory of the same pinned parent. Finder showed the [checkmark and cloud together](SYNC-PROBE.md#onedrive-on-mac-and-windows). Prompted by the owner, the same agent listed the new directory and returned the expected greeting on its first attempt without elevation or manual download.

The next trial tested both directions. The peer reported a scheduling warning from `nice` and a separate `Operation not permitted` from the probe during normal preflight. The probe did not identify the failing operation. Both Macs used scoped approval for the successful run. The peer joined once. No one changed settings or downloaded files manually. Automatic wake-up and offline availability remain unverified.

### Fresh Codex session

On the receiving Mac, a new workspace-write session with Codex CLI 0.179.0 read the existing 47-byte greeting. Temporary file creation failed with `errno 1` in both the OneDrive trial folder and the SAMS state directory, both outside the writable workspace. Git could not resolve the remote host, so authentication was untested. The baseline explicitly excluded elevation. No [approval request](runtimes/CODEX.md#folder-and-network-access) was made. A fresh arrival in that session remains untested.

With **Ask for approval** selected, the agent then requested approval for one temporary write in the SAMS state directory. Codex rejected the request before execution because `sandbox_approval` was false. The owner saw no prompt. The agent reported no folder permission tool even though `request_permissions` was true.

After the owner selected **Approve for me** in the same session, the agent reported that command escalation was available. The sandbox stayed in workspace-write mode with restricted networking. Automatic review approved one temporary write in the same state directory. The operation succeeded. The owner reported 30 seconds for the first review. No persistent rule was requested. This comparison cannot isolate the effect of the reviewer because the effective command policy also changed.

Two sequential repeats of the same command with the same escalation request succeeded. The agent reported total tool times of 1.8 and 1.6 seconds. The owner measured 16 seconds for the whole response. Neither run exposed review time or whether the reviewer reused a decision. These figures cannot predict approval times for a different command.

The peer repeated a noninteractive Git read. Hostname resolution failed again under normal permissions. A single approved read succeeded without a credential prompt in 5.4 seconds of tool time, including 0.581 seconds of command execution. The returned `HEAD` matched the coordinator's pinned fingerprint. On the coordinator, [SAMS doctor](PLAYBOOK.md#access) reported both local write and Git read failures under normal permissions. One approved diagnostic passed both checks and verified the remote's `main` fingerprint. Neither test attempted a push.

### Live idle delivery over private Git

The original peer session verified watcher ownership and went idle with authorization for one reply. The coordinator sent one synthetic request. The reply timestamp was 55 seconds after the request timestamp. The coordinator watcher logged acceptance by the active Codex turn 32 seconds after the reply timestamp. These times include polling and processing, and the timestamps come from different machines. They do not measure approval latency.

The owner confirmed that the peer replied without a human prompt or approval after it reported ready. One intake returned the expected complete body and matching thread and reply IDs. The coordinator marked it complete and found no outstanding work. The coordinator requested one-time approvals for the live commands. The peer's automatic review count is unknown. The [controlled idle tests](runtimes/CODEX.md#idle-delivery-with-preconfigured-access) measured operation with folder and network access already in place.

### Recommendation

One successful round trip per provider gives no reliability estimate. Pinning alone did not establish OneDrive read access. Verify both a fresh arrival and publication from the intended agent session. Both providers still need [transport acceptance](SYNC-SPEC.md#acceptance).

## Decision criteria

- **Required** — Preserve offline sends, message identity, per-route order and local recovery. Keep existing Git and shared-folder behavior. Use the same portable file contract for both providers.
- **Optional** — Use native file events to reduce detection latency. Periodic reconciliation must work alone. Offer a disposable connectivity check if it helps diagnose real client failures.
- **Excluded** — Provider credentials, direct cloud APIs, mandatory plugins, automatic sharing, shared live state, deletion-based confirmation and guaranteed delivery times. A direct API or [rclone](https://rclone.org/) could support other environments at the cost of another credential and transfer path.
- **Go/no-go** — Require the [failure cases](SYNC-SPEC.md#acceptance) on each claimed client and OS. Keep unsupported combinations explicit. A client that systematically excludes messages or needs manual downloads fails unattended delivery.
