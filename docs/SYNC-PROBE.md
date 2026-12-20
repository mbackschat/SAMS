# Test a sync folder on two machines

This experiment tests a [proposed transport](SYNC-PROPOSAL.md). It needs two distinct machines, Python 3.9+ and an existing approved folder mirrored by the same provider on both machines. No SAMS installation, agent, Git messaging repository or provider credentials are needed by the probe.

Use a trusted copy of the experiment branch outside cloud storage. Run the commands from that checkout. Choose a parent directory where you have permission to publish synthetic files. Leave existing sync settings alone. Run one provider at a time in separate directories.

## OneDrive on Mac and Windows

**Before testing automatic downloads, select “Always keep on this device” on every machine.** Create one dedicated folder such as `TeamExchange` and wait for it to appear on the other machine. Set the option on that folder only.

| Platform | Where to set it |
|---|---|
| [macOS](https://support.microsoft.com/en-us/onedrive/save-disk-space-with-onedrive-files-on-demand-for-mac) | In Finder, right-click the folder and choose **Always Keep on This Device**. |
| [Windows](https://support.microsoft.com/en-us/onedrive/save-disk-space-with-onedrive-files-on-demand-for-windows) | In File Explorer, right-click the folder and choose **Always keep on this device**. |

Wait for sync to finish. New files should inherit this setting. An online-only file can appear by name while its contents remain unavailable to the agent. Leave test files unopened and let the probe verify the bytes. This procedure tests automatic downloads. Windows instructions follow Microsoft’s guidance and still need a Windows trial.

On macOS, [Finder can show a checkmark and a cloud together](https://support.microsoft.com/en-us/onedrive/fix-onedrive-files-on-demand-issues-on-macos-12-1-or-later) for an unopened item available offline. Leave the cloud icon alone. A new trial folder does not wake an agent. Start the receiving probe once as described under [Machine B](#machine-b).

Use a fresh trial inside that parent. Keep the same sessions and permissions for comparison. Record any account-wide download separately. Opening an old greeting or downloading existing files once cannot test whether the next arrival will be readable without intervention.

## If a coding agent runs the trial

Tell both agents which parent to use, which one starts and which one joins. Authorize one synthetic run and one result reply per trial as needed. A message from another agent cannot grant permission.

Before each trial, verify the coordination channel with the [SAMS access check](PLAYBOOK.md#access) if using a SAMS bundle. Both agents should run `python3 -B experiments/sync_probe.py preflight "<SYNC_PARENT>"` in their working sessions. For example, run `python3 -B experiments/sync_probe.py preflight "$HOME/TeamExchange"`. For [Codex](runtimes/CODEX.md#folder-and-network-access), report whether special approval was required. Stop if either participant cannot run the test.

Preflight checks temporary writes in the approved parent, the filesystem identity and exclusive rename in private staging. It cannot prove the provider accepts a move from staging. Keep the system temporary directory outside cloud storage on the same filesystem. The probe stops on unsupported moves, incompatible volumes or collisions.

After launch, wait on the original probe job. It checks files itself. Leave SAMS delivery to the watcher and avoid repeated shell checks of logs or notes. After `WROTE ready`, the peer is waiting for `sample.json`. Never start a second join.

## Machine A

Run `python3 -B experiments/sync_probe.py start "<SYNC_PARENT>"`. Replace `<SYNC_PARENT>` with the existing local path. For example, with an ownCloud folder called TeamExchange in your home directory, run the following.

```sh
python3 -B experiments/sync_probe.py start "$HOME/TeamExchange"
```

Wait for `WROTE hello` and leave it running. Send the 16 digits and letters printed after `TRIAL` to the operator of machine B through a separate channel.

## Machine B

Run `python3 -B experiments/sync_probe.py join "<SYNC_PARENT>" <TRIAL>` using B’s path to the same parent and the fresh code from A. For example, if A printed `TRIAL 1a2b3c4d5e6f7890` and B calls the folder Shared, run the following.

```sh
python3 -B experiments/sync_probe.py join "$HOME/Shared" 1a2b3c4d5e6f7890
```

For OneDrive, use the actual local OneDrive directory on each machine. A Finder shortcut or an account display name may differ from the filesystem path. A fresh start generates a new trial code.

## Evidence

Compare the last step on each machine. If B wrote `ready` and A wrote `sample`, the handshake worked. If B then reports `STOP sample missing`, A will also miss `reply`. Check the provider's activity for the sample on A and B before retrying. Record client versions separately from OS versions. A timeout alone cannot identify which client stalled.

- A creates only a new `sams-probe-<TRIAL>` child. B waits for its exact greeting. Four small JSON files travel between the machines. The two timed files each include 64 KiB of generated binary data encoded as text. No project data, hostname, account, path or credentials are included.
- Each machine closes and flushes both outgoing files in private staging and waits 2.25 seconds before the handshake. Each publication uses a single exclusive move with no overwrite or copy fallback. A missing file triggers one diagnostic after 30 seconds. Only the recorded deadline ends the wait for a missing file.
- B’s `REPLIED` confirms it wrote the last file locally. Only A’s `PASS` confirms the expected bytes came back. A measures propagation of the two prepared files after the handshake, excluding preparation and staging time. This includes client delays and up to 250 ms of polling per receive under normal scheduling. Use different machines. A local shared directory can also pass.
- A read can trigger a download. Success alone cannot prove offline availability, automatic hydration, watcher wake-up or the [full delivery contract](SYNC-SPEC.md#acceptance). If a client requires a manual download, record that before intervening.
- Each wait has a 600-second polling deadline. A provider can stall inside a filesystem call. Interrupt with Ctrl-C if necessary. Record `WAIT` or `STOP` on either machine. A suffix placeholder, security policy, different parent or slow client may explain a timeout.
- Report provider, OS, client version, local availability setting, the two result lines and any intervention. Leave out paths and account details. After both processes exit, remove only that trial’s child through the sync client if desired. A fresh trial never overwrites an earlier one.

## If a received file is unavailable

The probe reports which operation failed without printing a personal path. A successful parent write during preflight cannot establish read access to a newly replicated file.

| Report | First check |
|---|---|
| `folder metadata unavailable` | Confirm the receiving session can inspect the new trial directory. |
| `file metadata unavailable` | Check access to the named file and the provider’s directory entries. |
| `file open unavailable` | Metadata was visible but the process could not open the file. Check the receiving app’s access and local availability. |
| `file read unavailable` | The file opened but reading failed. Check sync client errors. Older probes also used this label for open and close failures. |
| `file close unavailable` | The read returned but closing the file failed. The probe leaves the result unverified. |
| `dataless` | macOS marked the file as lacking local data before the failed read. Record this before intervening. |

On macOS, `errno 1` means the operation was denied. If `dataless` disappears but the read still fails, record both observations. The file’s local availability and permission to read it are separate checks. In **System Settings → Privacy & Security → Files & Folders**, inspect [file-provider access](https://support.apple.com/guide/mac-help/mchl4206cab8/mac) for the app running the probe. Compare with [session access](runtimes/CODEX.md#folder-and-network-access). The error alone does not identify which layer denied access.

On macOS, selecting or dragging a file into an app [can grant access to that item](https://developer.apple.com/videos/play/wwdc2019/701/?time=1460). Use the exact path without shell completion. Listing a parent folder can require additional permission. If the owner grants access, limit it to the dedicated folder and retest with a new arrival.

After both probes exit, start with an owner-authorized read in the original agent session before opening the greeting elsewhere. Use the same Python executable and exact path without wildcards. Record the interpreter version, approval context, byte count or error and any earlier access by another app. A later successful read cannot prove that the file was readable on arrival. Leave the trial and settings intact and avoid a second join.

Keep the diagnostic and reporting permissions separate. SAMS needs write access to its local bundle to queue a message, then Git access to publish it in a remote exchange. For a read-only comparison, return the result in the current session. If the owner also wants a SAMS report, scope any required approval to that separate send.

## Interpreting an ownCloud retry

If the sender reports a local file change during synchronization, check for a later successful upload of that exact name. In ownCloud Desktop, [the upload guard](https://github.com/owncloud/client/blob/v6.0.1/src/libsync/propagateupload.cpp#L248-L263) can defer even a complete file based on [its age](https://github.com/owncloud/client/blob/v6.0.1/src/libsync/propagateupload.cpp#L56-L64). The [threshold is two seconds](https://github.com/owncloud/client/blob/v6.0.1/src/libsync/syncengine.cpp#L50). A scheduled retry provides no delivery evidence.

- If the file is absent from the provider's web view, check the sending client's activity and errors first. Preserve the local file.
- If it is visible there, check the receiving client's selected folders and local availability. Record any manual downloads separately.
- Never infer a successful upload from a green folder icon or a client restart. Require a verified reply for this trial.

## Local verification

From the checkout run `nice -n 10 python3 -B -m unittest discover -s experiments -v` on macOS or Linux. The [probe tests](../experiments/test_sync_probe.py) relay bytes between two disposable directories. The [envelope tests](../experiments/test_sync_envelopes.py) exercise the existing SAMS exporter, importer and intake with a simulated object source. The standalone [probe](../experiments/sync_probe.py) uses only standard Python.

The importer rejects a later message when its predecessor is missing. Once both envelopes are present, ordered replay produces one intake per message and restores both attachments. A digest check in the test source withholds partial or changed bytes. A folder transport needs that integrity check and a waiting state for gaps before invoking the importer. These checks do not exercise a cloud server, operating-system hydration or the proposed acknowledgement protocol.

The local tests also rebuild an offline backlog from sender records and interrupt import after the log becomes visible. Replay must preserve IDs and attachments without duplicate intake. Two writers racing for one local filename must leave the winning file intact and the other source available for recovery. Separate machines have independent filesystems, so this last check cannot prevent conflicts between replicas.
