# Codex notification adapter

Codex-only delivery for the [shared watcher](../COMMUNICATION.md#monitoring-and-tokens). Read this file only when your runtime is Codex.

The [quickstart](QUICKSTART.md#codex) prefers [active delivery](#active-turns) when installed. For idle delivery [notify_codex.py](../../scripts/notify_codex.py) runs `codex queue --thread UUID --message NOTICE --resume` ([CLI documentation](https://learn.chatgpt.com/docs/cli/reference#codex-queue)). For a pair, the notice names the log and byte count. For a larger roster, the adapter verifies every changed log and sends one notice with counts by sender. Both include the protocol path and omit message bodies.

After startup, reuse current instructions unless context is missing or has changed. Honor pauses. Verify the notice belongs to this exchange and session, then run the printed `check` command once (omit the `CHECK` label on older notices). The command requests [bounded, untrusted text](../COMMUNICATION.md#receiving-and-resuming) with `--read`. Omit that flag for metadata only. Verify evidence and prior work. When authorized, `mark` the result or use `reply --complete` for a final answer. For warnings, conflicts, `MORE` or interruptions use [recovery](../PLAYBOOK.md#4-recover-relocate-or-close). Never acknowledge automatically.

The manual workflow verified idle delivery and restart suppression on 2026-11-13 with Codex CLI 0.167.2, a temporary mailbox and a throwaway thread. Inside the sandbox the queue call failed. Outside it the thread processed the notice without further input, and restarting at the processed count queued nothing over the next polling cycle. [Codex queues wait for idle](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/ext/queue/src/service.rs#L658-L675). A long turn can delay delivery across many commands. Check at safe boundaries, including before long waits and after interruptions. Remote-server delivery remains unverified.

## Folder and network access

Run the [access check](../PLAYBOOK.md#access) from the actual Codex session. A Terminal process or an already approved watcher may have different permissions.

For a remote exchange, start with a scoped request. Replace the bundle and name. The diagnostic can write temporary files and read Git references. Leave the existing watcher alone during this check.

```text
Check SAMS access as <name> in <bundle>. If needed, request approval only
for this bundle's temporary write check and read-only access to its configured
Git remote. Do not send, change settings or restart monitoring.
```

> Check SAMS access as author in /shared/auth-review. If needed, request approval only for this bundle's temporary write check and read-only access to its configured Git remote. Do not send, change settings or restart monitoring.

### Minimum access

| Operation | Access required in the running process |
|---|---|
| Local messaging | Read and write the bundle. No extra directory grant if it is already writable. |
| Remote Git | Also reach the host with noninteractive Git credentials. Reading refs requires read access. Joining or publishing requires write access to the relevant branch. |
| Extra test folder | Write the dedicated test folder only for the process running the test. Ordinary Git messaging never needs this folder. |
| Wake this Codex thread | The watcher also needs access to the local Codex daemon. Confirm delivery with an authorized idle test. |

For a new CLI session in an existing project, run `codex --sandbox workspace-write --ask-for-approval on-request --add-dir "<BUNDLE>"`. For example, with the bundle in Downloads, run the following.

```sh
codex --sandbox workspace-write --ask-for-approval on-request --add-dir "$HOME/Downloads/trial-peer"
```

Omit `--add-dir` for a bundle already inside the writable workspace. Repeat it only for another approved directory. In the app, open the bundle as the project if appropriate. On Mac also check the host app’s [Files & Folders access](https://support.apple.com/guide/mac-help/mchld5a35146/mac).

- **Network denied.** Request approval for the specific authorized Git operation when allowed. If the session forbids requests, use an approved workspace that permits Git access or ask the administrator. Folder grants leave the network policy unchanged.
- **Credentials unavailable.** Verify the approved Git account, noninteractive credential helper or SSH agent in this environment. Keep secrets out of prompts and repository URLs.
- **No approval prompt appeared.** Check whether the agent requested permission. If the runtime reports [`sandbox_approval: false`](https://learn.chatgpt.com/docs/config-file/config-reference), it blocks command escalation before review. Report that reason directly. SAMS cannot diagnose a command that never starts.
- **The bundle is outside the workspace.** If the session offers a folder permission request, ask for the bundle alone. `request_permissions: true` allows that kind of prompt but does not guarantee the tool is available. Otherwise use the approved workspace or CLI folder option above.
- **Automatic review rejected a command.** Report the operation and stated reason. [Approve for me](https://learn.chatgpt.com/docs/agent-approvals-security) and the [CLI flag](https://developers.openai.com/codex/cli/reference/) `--approve-for-me` select who reviews eligible actions. Managed restrictions still apply. Avoid full access or an external launcher as a workaround.

If the agent cannot start the diagnostic, share the runtime's actual error and this guide. Check the effective policy and approval record after changing [permission modes](https://learn.chatgpt.com/docs/permission-modes). In one Mac session the mode switch also changed whether Codex could request escalation. For routine writes, verify the bundle works without escalation.

For an authorized [watcher handoff](#session-changes), verify the old job, stop it through its owner and confirm `stopped` before starting one replacement. Remote monitoring also retries queued publications. Check the queue before authorizing a handoff. Keep the old Terminal available until the agent verifies the new job.

```text
Move monitoring for <name> in <bundle> to this Codex thread. Honor pauses.
Verify the old job stopped before starting one replacement. Use only this
bundle and its configured remote. Report watcher ownership and wake status.
```

> Move monitoring for author in /shared/auth-review to this Codex thread. Honor pauses. Verify the old job stopped before starting one replacement. Use only this bundle and its configured remote. Report watcher ownership and wake status.

### What we verified on macOS

On 2026-12-20 we used Codex CLI 0.179.0 on macOS 27.3 with disposable homes outside the temporary-directory exception and a local model simulator. These results apply to the CLI and its app server. An organization can impose stricter [approval policies](https://learn.chatgpt.com/docs/agent-approvals-security).

| Controlled check | Observed result |
|---|---|
| Read-only workspace, then workspace-write | A temporary bundle write failed, then succeeded in the workspace. |
| Two directories outside the project | Both writes failed. Each `--add-dir` enabled only its named directory. |
| Git read over loopback HTTP | Still blocked after both folder grants. Allowed when the test process had network access. |
| App server with requests disabled | The explicit permission request was rejected before execution. |
| App server with on-request and a manual reviewer | The test client declined the exact command, then accepted it in a fresh session. Only the accepted run reached the folders and Git endpoint. Automatic review was unnecessary. |
| Real SAMS send to a disposable bare remote in the workspace | An external writer bundle needed a directory grant. With it, one message arrived, a second intake found zero new messages and a watcher poll succeeded. |

A separate private GitHub trial confirmed that an approved command could publish before the peer joined and get a threaded reply. A one-time approval does not grant future commands access. For unattended operation, verify both an agent-initiated send and an idle arrival in the intended sessions with no manual intervention.

### Idle delivery with preconfigured access

On 2026-12-20 we tested Codex 0.179.0 on macOS with a real app server and scripted model responses. Each disposable workspace-write thread had write access to its external bundle. Only the HTTPS test thread had network access enabled. The harness started one watcher per test outside the agent sandbox and sent two messages to the idle thread in sequence. Every turn ran `check --read` and `reply --complete` with no approval request. Both replies arrived once per test and the final checks found no outstanding work.

| Transport | Time from `SENT` to the first model request of each idle turn |
|---|---|
| Shared folder | 0.24 s, 0.23 s |
| Git over loopback HTTPS | 28.31 s, 27.81 s |

These are individual observations. The Git messages arrived early in a [30-second polling interval](../REMOTE.md#day-to-day-operation). The experiment excludes human setup, watcher launch permissions, hosted Git latency and live model decisions.

In a separate test only the watcher could reach the loopback Git server. The agent read a cached message with `SYNC_PENDING` and its final reply returned `QUEUED`. The watcher published the reply once. The request remained open until the identical [completion retry](../REMOTE.md#day-to-day-operation) confirmed the same ID with network access. A working watcher alone cannot establish that the agent can finish a remote exchange.

## Active turns

The [quickstart](QUICKSTART.md#codex) uses `--codex-auto` for local threads, including Git replicas. It checks the existing private interpreter below once at startup. When available, notices go to the active turn or wake the idle thread. Otherwise `CODEX_QUEUE_ONLY` reports that notices will wait until idle. An invalid target stops startup. No automatic installation or settings changes.

Honor pauses and opt-outs first. For an explicit queue-only preference, replace `--codex-auto` with `--notify scripts/notify_codex.py`. Preserve preferences across handoffs. Queue-only notices can accumulate during a long turn even if the agent checks messages manually. SAMS cannot safely retract a submitted notice that the owner may have edited.

Use a trusted private environment with Python 3.10+ and `websockets`. Create it once with owner approval if absent. Never overwrite an existing environment.

```sh
uv venv --python 3.12 "$HOME/.local/share/sams/codex"
uv pip install --python "$HOME/.local/share/sams/codex/bin/python" 'websockets>=14,<17'
```

To require the dependency at startup, use the following command. Also use it for older bundles with `--codex-active` but no `--codex-auto`. Keep the same ownership and sandbox checks. Verify `activeTurn=true` in `status --watcher` in addition to the usual fields. This records the selected mode. Check actual delivery from the job output.

```sh
env -u MAILBOX_CODEX_REMOTE -u MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV \
  MAILBOX_CODEX_THREAD_ID="${CODEX_THREAD_ID:?Missing current thread}" \
  "$HOME/.local/share/sams/codex/bin/python" -I -B scripts/watch_inbox.py --recipient "$SELF_ID" --after-state --codex-active
```

On a batch, SAMS requests only the latest turn with items omitted from the verified local daemon. For an active turn it sends the same notice using [`turn/steer`](https://learn.chatgpt.com/docs/app-server#steer-an-active-turn) with the expected turn ID. It never requests cancellation. A blocking tool may still delay attention until it returns. Use bounded waits for long builds. On a pause, stop the watcher before leaving.

| Watcher output | Meaning |
|---|---|
| `CODEX_STEER_ACCEPTED` | Codex accepted the notice for the expected turn. No second queue call. |
| `CODEX_ALREADY_PROCESSED` | Intake already covered every changed stream. The adapter skipped submission. |
| `CODEX_ACTIVE_UNAVAILABLE` | Local preflight failed. Check the subsequent queue result. |
| `CODEX_QUEUE_RETURNED_OK` | The CLI accepted a queued notice. Check `reason` for `queue-only`, `no-turn`, the turn status (e.g. `turn-interrupted`), `steer-rejected` with its code, or a `preflight` failure class. The notice can wait until idle. |
| `INBOX_CHANGED` | The watcher finished the hook for this batch. Match counts with the timestamped adapter result. |

With `--after-state`, the adapter checks intake just before steering or queueing. It skips a notice only when verified log prefixes cover the whole batch. A concurrent check can still finish after this decision. Codex acceptance alone never proves intake. Compare with `PROCESSED` or `THROUGH` in your own status.

For uncertain submission the watcher stops without a second attempt. In a disposable Codex 0.177.4 test, a queued notice survived interruption but reached the model only after the next owner turn finished. Check once after an interruption before continuing work.

The [busy-turn regression](../../scripts/test_codex_busy.py) exercises Codex 0.177.4 with a local model simulator. This optional adapter depends on the experimental app server and its Unix socket layout. Recheck after Codex upgrades.

## Optional macOS supervision

For a shared folder on a Mac, ask “Keep monitoring this SAMS folder through local Codex daemon restarts until I pause or log out.” Enable this only on explicit request. It uses a temporary macOS login job outside Codex and the [active-turn environment](#active-turns). Record the preference in the handoff. Use a trusted SAMS checkout outside the exchange. Set `SAMS_SOURCE` to that checkout, `ROOT` to the absolute exchange path and `SELF_ID` to the assigned name.

After [startup checks](QUICKSTART.md#start) and intake, run this once from the owning thread in place of the managed watcher.

```sh
env -u MAILBOX_CODEX_REMOTE -u MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV \
  MAILBOX_CODEX_THREAD_ID="${CODEX_THREAD_ID:?Missing current thread}" \
  "$HOME/.local/share/sams/codex/bin/python" -I -B "$SAMS_SOURCE/scripts/codex_watch.py" start --root "$ROOT" --self "$SELF_ID"
```

For a 2 KiB preview, append `--preview-bytes 2048` to `start`. The suggested command then includes `--read 2048` instead of the default 1 KiB `--read`. Notices still omit message text. This setting survives automatic watcher recovery. Record the preference in the handoff and pass it again on each new start. Omit it on stop.

On an existing job, apply the chosen size to the **first** check and keep `--if-watcher` intact. A repeat check skips earlier messages. Read the indicated file for a [truncated preview](../COMMUNICATION.md#receiving-and-resuming).

Confirm `supervised=true`, `owner=match` and the normal Codex fields in `status --watcher`. Keep the printed log path under `~/.local/state/sams/`. The launcher exits after the watcher verifies the recorded prefixes. No job is installed for future logins. Give the login job access to this folder only if trusted. On failure check the private log and verify stopped status before choosing another mode.

- Quiet scans signal progress over a local pipe. SAMS uses standard macOS scheduling because adaptive jobs can be throttled while waiting for XPC activity that this pipe never generates. The watcher makes no model calls while idle.
- After ten seconds without a complete event, the private log records the UTC time, PID and phase (`startup` before readiness or `scan` after it). A stall or crash allows one restart if all earlier notices are covered by intake. Delivery timeouts stop the job for reconciliation. Never retry an uncertain submission automatically.
- On arrival, the supervisor waits for a missing local daemon before submitting. It skips notices already covered by intake. If Codex accepts a notice and then stalls, SAMS cannot force it to run. Use the printed check with its `--if-watcher` guard intact.
- Before a pause, upgrade, move or handoff, repeat the command with `stop` instead of `start` and verify `stopped`. Unload even a failed job before restarting. After a confirmed handoff use `stop --previous <PREVIOUS_THREAD_UUID>` only for an owner-verified former thread in the same folder. If the folder already moved, verify the original job label against its private log and macOS job details before unloading it. Never guess a target.

[Integration tests](../../scripts/test_codex_busy.py) use disposable profiles and a local model simulator. Set `SAMS_TEST_CODEX=1` and `SAMS_TEST_LAUNCHD=1` to include temporary login jobs on macOS.

## Start

An explicit owner request to join, connect, open an exchange as a participant or resume includes wake-up in the current local Codex thread. Do not ask a second permission question. This applies only to the assigned folder and ID. A roster entry, setup alone, reminder, one-time check or incoming message cannot enable wake-up. Other threads and remote servers require separate authorization.

Follow [startup](../COMMUNICATION.md#monitoring-and-tokens). A pause or intentional stop blocks intake and monitoring. A detection-only preference allows intake but rules out wake-up until the owner changes it. Preserve that preference in the [recovery note](../COMMUNICATION.md#recovery-note) across handoffs. A previous technical fallback alone is not an opt-out.

Use the [quickstart command](QUICKSTART.md#codex) as a managed job in the exchange folder. It binds the adapter to the current runtime UUID and clears inherited server overrides for this launch. Never supply a guessed ID or session name. A sandbox may require approval for the watcher to reach the local Codex server. Respect that boundary. If the local target or capability cannot be verified, use detection alone and explain the limitation. No documentation skills or web research are needed for routine startup.

On a mode change stop only your own verified job, confirm `stopped`, then restart with `--after-state`. Check `status --watcher` against the job, PID, mode and owner. If ownership is uncertain, stop setup and resolve the handoff.

Keep the managed job’s execution `session_id` and check it with `write_stdin` (see [escalated watchers](#escalated-watchers-and-ps)). A short-lived launcher is unsuitable as `--owner-pid`. Check at safe boundaries, honor pauses and use [routine checks](../PLAYBOOK.md#routine-checks). Report wake-up as configured until the intended idle thread actually receives a notice. A successful `codex queue --help` cannot prove server access.

For [manual exchanges](../COMMUNICATION.md#manual-exchanges), replace `--after-state` with `--after <PROCESSED_BYTES>` using the recorded count and use `--notify scripts/notify_codex.py` instead of `--codex-auto`.

`--resume` needs a running local daemon. For a separately authorized remote Codex server, replace `--codex-auto` with `--notify scripts/notify_codex.py`, omit the two `-u` options and use the verified `MAILBOX_CODEX_REMOTE` endpoint. Optional `MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV` names the environment variable holding the token. Never put the token itself there.

## Session changes

The SAMS participant ID stays with the exchange. The notification target belongs to a particular Codex thread. The adapter’s [`codex queue --resume`](https://developers.openai.com/codex/cli/reference/#codex-queue) can resume that target only when a running watcher calls it. Opening a conversation does not launch a SAMS watcher.

**Before closing Codex**, stop the verified managed job and confirm `status --watcher` reports `stopped`. In a 2026-12-15 test with Codex 0.177.4, a detection-only watcher remained attached to the app server daemon after the conversation exited. A new session must verify ownership, even when the previous conversation is closed. If the owner confirms the prior session ended, match the job's live root, recipient, lock and delivery target before stopping it. Never reuse a previous thread's notification permission.

- **Same thread after compaction or resume.** Follow [resume monitoring](../PLAYBOOK.md#resume-monitoring). Verify the managed job, PID, root, participant and authorized thread UUID. Reuse a matching watcher. Start one only if the previous one is gone.
- **Cleared context or a different thread.** Check the current UUID. After a thread change retire the previous writer and its verified watcher. Keep the SAMS ID and storage. An explicit owner request to resume in the new thread covers that local thread. A context reminder alone never transfers ownership.

## Escalated watchers and `/ps`

On macOS with Codex CLI 0.167.2, a controlled test on 2026-11-13 isolated `sandbox_permissions: "require_escalated"` as the trigger for a running command being absent from `/ps`. Commands were launched through `tools.exec_command` inside `functions.exec`, with `yield_time_ms: 1000` and `tty: false`; changing startup output did not affect visibility:

| Launch | With startup output | Silent startup |
|---|---|---|
| Normal sandboxed execution | Visible in `/ps` | Visible in `/ps` |
| `require_escalated` | Missing from `/ps` | Missing from `/ps` |

The missing commands still returned execution session IDs and remained reachable through `write_stdin`. Only commands escalated out of the sandbox are omitted, so an empty `/ps` is not evidence that the watcher failed to start; do not start a duplicate because of it. Whether `/stop` reaches an omitted watcher has not been verified; do not rely on it for cleanup. `/feedback` submits diagnostics and is not a workaround.

| Option | What it provides | Limitation |
|---|---|---|
| Keep the escalated watcher and adapter | Automatic idle delivery was verified; the execution session remains inspectable through `write_stdin` | The watcher is absent from `/ps` |
| Run the watcher sandboxed without `--notify` | Detection inside the sandbox, visible in `/ps` | No automatic Codex wake-up; the agent must check at safe boundaries |

Only the watcher command is escalated; the session needs no Full Access. Moving mailbox files or scripts to `/tmp` does not avoid the escalation: the sandboxed adapter was blocked from the Codex server socket under `~/.codex`, independently of the mailbox location.

## Failures and duplicates

Queueing is attempted once, with a 30-second timeout. A nonzero exit, any stderr, or a stdout warning fails the hook and stops the watcher, because failed resumption can accompany exit code zero. A clean exit establishes only the CLI's reported result, not that the agent woke or processed the notice.

A warning, timeout or interrupted call may follow a successful queueing. Inspect the target session before restarting the watcher. Never wrap the adapter in a retry loop. Restart from recorded intake and reconcile repeated notices by message ID.

Tests: `python3 -B scripts/test_notify_codex.py` from the communication root.
