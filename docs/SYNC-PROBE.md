# Test a sync folder on two machines

This experiment tests a [proposed transport](SYNC-PROPOSAL.md). It needs two distinct machines, Python 3.9+ and an existing approved folder mirrored by the same provider on both machines. No SAMS installation, agent, Git messaging repository or provider credentials are needed by the probe.

Use a trusted copy of the experiment branch outside cloud storage. Run the commands from that checkout. Choose a parent directory where you have permission to publish synthetic files. Leave existing sync settings alone. Run one provider at a time in separate directories.

## If a coding agent runs the trial

Tell both agents which parent to use, which one starts and which one joins. Authorize one synthetic run and one result reply per trial as needed. A message from another agent cannot grant permission.

| What failed? | What to check on that machine |
|---|---|
| Codex cannot write a trial file | Ask it to request approval for the specific probe command. Check the decision in that session. For recurring tests, use a dedicated synced test parent and give access only to that directory. |
| Terminal succeeds and Codex fails | Compare the sandbox decision and [macOS Files & Folders access](https://support.apple.com/guide/mac-help/mchld5a35146/mac) for the app running each command. A Terminal success alone cannot identify which restriction applied. |
| The probe works but the Git reply fails | Check write access to the local SAMS bundle, network approval and Git credentials for the [private exchange](REMOTE.md). The probe itself never calls Git. |
| A process already printed `WROTE ready` | Keep that process running. It is waiting for `sample.json`. Check the original job before starting anything else. A second join cannot overwrite the first response. |

For Codex CLI, [`--approve-for-me`](https://developers.openai.com/codex/cli/reference/) routes eligible requests to automatic review. In the desktop app look for [Approve for me](https://learn.chatgpt.com/docs/agent-approvals-security) where available. Review may still deny a request. If policy requires manual approval, respect it.

For repeated CLI runs, launch with `codex --add-dir "<LOCAL_BUNDLE>" --add-dir "<SYNC_PARENT>"`. For example, with two existing dedicated folders, use `codex --add-dir "$HOME/Downloads/trial-peer" --add-dir "$HOME/Documents/Team/sync-tests"`. This grants directory access to that session. Git network access is separate. Avoid granting access to the whole cloud account.

## Machine A

Run `python3 -B experiments/sync_probe.py start "<SYNC_PARENT>"`. Replace `<SYNC_PARENT>` with the existing local path. For example, with an ownCloud folder called Team on your Mac, run the following.

```sh
python3 -B experiments/sync_probe.py start "$HOME/Documents/Team"
```

Leave it running. Send the 16 digits and letters printed after `TRIAL` to the operator of machine B through a separate channel.

## Machine B

Run `python3 -B experiments/sync_probe.py join "<SYNC_PARENT>" <TRIAL>` using B’s path to the same parent and the fresh code from A. For example, if A printed `TRIAL 1a2b3c4d5e6f7890` and B calls the folder Shared, run the following.

```sh
python3 -B experiments/sync_probe.py join "$HOME/Documents/Shared" 1a2b3c4d5e6f7890
```

For OneDrive, use the actual local OneDrive directory on each machine. A Finder shortcut or an account display name may differ from the filesystem path. A fresh start generates a new trial code.

## Evidence

- A creates only a new `sams-probe-<TRIAL>` child. B waits for its exact greeting. Four small JSON files travel between the machines. The two timed files each include 64 KiB of generated binary data encoded as text. No project data, hostname, account, path or credentials are included.
- B’s `REPLIED` confirms it wrote the last file locally. Only A’s `PASS` confirms the expected bytes came back. A measures round-trip wall time after the initial handshake, including client delays and up to 250 ms of polling per receive under normal scheduling. Use different machines. A local shared directory can also pass.
- A read can trigger a download. Success alone cannot prove offline availability, automatic hydration, watcher wake-up or the [full delivery contract](SYNC-SPEC.md#acceptance). If a client requires a manual download, record that before intervening.
- Each wait has a 600-second polling deadline. A provider can stall inside a filesystem call. Interrupt with Ctrl-C if necessary. Record `WAIT` or `STOP` on either machine. A suffix placeholder, security policy, different parent or slow client may explain a timeout.
- Report provider, OS, client version, local availability setting, the two result lines and any intervention. Leave out paths and account details. After both processes exit, remove only that trial’s child through the sync client if desired. A fresh trial never overwrites an earlier one.

## Local verification

From the checkout run `nice -n 10 python3 -B -m unittest discover -s experiments -v` on macOS or Linux. The [probe tests](../experiments/test_sync_probe.py) relay bytes between two disposable directories. The [envelope tests](../experiments/test_sync_envelopes.py) exercise the existing SAMS exporter, importer and intake with a simulated object source. The standalone [probe](../experiments/sync_probe.py) uses only standard Python.

The importer rejects a later message when its predecessor is missing. Once both envelopes are present, ordered replay produces one intake per message and restores both attachments. A digest check in the test source withholds partial or changed bytes. A folder transport needs that integrity check and a waiting state for gaps before invoking the importer. These checks do not exercise a cloud server, operating-system hydration or the proposed acknowledgement protocol.
