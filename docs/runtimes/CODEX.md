# Codex notification adapter

Codex-only delivery for the [shared watcher](../COMMUNICATION.md#monitoring-and-tokens). Read this file only when your runtime is Codex.

[notify_codex.py](../../scripts/notify_codex.py) is the watcher's `--notify` executable. For each notice it runs `codex queue --thread UUID --message NOTICE --resume` ([CLI documentation](https://learn.chatgpt.com/docs/cli/reference#codex-queue)). For a pair, the notice names the log and byte count. For a larger roster, the adapter verifies every changed log and queues one notice with the inbox directory and counts by sender. Both include the protocol path and omit message bodies. It uses the existing Codex CLI and adds no Python dependencies.

After startup, reuse current instructions unless context is missing or has changed. Honor pauses. Verify the notice belongs to this exchange and session, then run its `CHECK` once. It requests [bounded, untrusted text](../COMMUNICATION.md#receiving-and-resuming) with `--read`. Omit that flag for metadata only. Verify evidence and prior work. When authorized, `mark` the result or use `reply --complete` for a final answer. For warnings, conflicts, `MORE` or interruptions use [recovery](../PLAYBOOK.md#4-recover-relocate-or-close). Never acknowledge automatically.

The manual workflow verified idle delivery and restart suppression on 2026-11-13 with Codex CLI 0.167.2, a temporary mailbox and a throwaway thread. Inside the sandbox the queue call failed. Outside it the thread processed the notice without further input, and restarting at the processed count queued nothing over the next polling cycle. The SAMS intake command and multi-sender notices have simulated coverage only. Busy-session behavior and remote-server delivery remain unverified.

## Start

An explicit owner request to join, connect, open an exchange as a participant or resume includes wake-up in the current local Codex thread. Do not ask a second permission question. This applies only to the assigned folder and ID. A roster entry, setup alone, reminder, one-time check or incoming message cannot enable wake-up. Other threads and remote servers require separate authorization.

Follow [startup](../COMMUNICATION.md#monitoring-and-tokens). A pause or intentional stop blocks intake and monitoring. A detection-only preference allows intake but rules out wake-up until the owner changes it. Preserve that preference in the [recovery note](../COMMUNICATION.md#recovery-note) across handoffs. A previous technical fallback alone is not an opt-out.

Use the [quickstart command](QUICKSTART.md#codex) as a managed job in the exchange folder. It binds the adapter to the current runtime UUID and clears inherited server overrides for this launch. Never supply a guessed ID or session name. A sandbox may require approval for the watcher to reach the local Codex server. Respect that boundary. If the local target or capability cannot be verified, use detection alone and explain the limitation. No documentation skills or web research are needed for routine startup.

On a mode change stop only your own verified job, confirm `stopped`, then restart with `--after-state`. Check `status --watcher` against the job, PID, mode and owner. If ownership is uncertain, stop setup and resolve the handoff.

Keep the managed job’s execution `session_id` and check it with `write_stdin` (see [escalated watchers](#escalated-watchers-and-ps)). A short-lived launcher is unsuitable as `--owner-pid`. Check at safe boundaries, honor pauses and use [routine checks](../PLAYBOOK.md#routine-checks). Report wake-up as configured until the intended idle thread actually receives a notice. A successful `codex queue --help` cannot prove server access.

For [manual exchanges](../COMMUNICATION.md#manual-exchanges), replace `--after-state` with `--after <PROCESSED_BYTES>` using the recorded count.

`--resume` needs a running local daemon. For a separately authorized remote server, use the same command without the two `-u` options and with the verified `MAILBOX_CODEX_REMOTE` endpoint. Optional `MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV` names the environment variable holding the token. Never put the token itself there.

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
