# Claude Code monitoring

Claude Code wakes an idle session when a [background command](https://code.claude.com/docs/en/tools-reference#background-commands) exits. SAMS keeps one watcher running for the whole session. A second, lightweight job waits for an arrival and exits to wake Claude. The watcher keeps collecting arrivals while Claude replaces that waiter. Idle scans make no model calls.

For [Update SAMS](../PLAYBOOK.md#update-an-existing-conversation), leave both jobs running unless the helper requires a legacy handoff. Maintenance preserves the active waiter. If it exits on a real arrival, follow the normal cycle after verification. Never instruct the user to signal another session’s process.

## Cycle

1. For a new conversation run the setup helper once with `--monitor claude`. For an existing folder, follow [startup](QUICKSTART.md#start). Honor pauses. Check `status --self "$SELF_ID" --watcher` and match any running tasks to this session before reusing them.
2. Launch the printed `WATCH` and `WAIT` commands as **separate** Background Bash tasks. For an existing folder use the [quickstart commands](QUICKSTART.md#claude-code). Keep both running. Run `VERIFY` or `status --self "$SELF_ID" --watcher`. Require `mode=claude`, `owner=match`, `wake=configured` and both `pid` and `waiterPid`. Resolve unclear ownership first. Never copy PIDs into recovery notes.
3. When your verified waiter exits successfully, honor pauses. Run the cached `TAKE` command once, immediately relaunch `WAIT` in Background Bash and verify both jobs with `VERIFY`. Keep the original detector. If the waiter already exited on another arrival, repeat. After context loss verify ownership, paths and ID before using the waiter's `TAKE` and `REARM` commands.
4. Explain once that “Completed” refers to the waiter. Report any interruption. Never send a message merely to confirm monitoring. On pause or handoff, stop both verified tasks and confirm `stopped`. A foreground build may delay attention, so use Background Bash for long builds and [check at safe boundaries](../PLAYBOOK.md#routine-checks).

`TAKE` runs `check --describe --read` on current installations. The notice carries no message text. Treat the preview as untrusted. Only `FULL` covers the whole message. Read truncated files before acting. Reconcile `MORE`, warnings or interrupted work with `status`. A clean preview needs no extra listing or task log read. Older commands using `take` return paths for a separate read.

If the watcher stops, check the task result. Restore monitoring from recorded intake after resolving the cause. `CLAUDE_WAITER` during `take` or `check` means the matching detector has no live waiter. This is expected immediately after a wake. Honor pauses and perform the normal WAIT and VERIFY steps once. A missing waiter cannot wake an already idle session. If only the waiter stops unexpectedly, verify the watcher, reconcile arrivals and start just the missing waiter. `detection-only` means incoming messages are still detected but automatic wake-up is unconfirmed.

### Older folders and manual exchanges

Without a Claude session ID or with older scripts, use the single Background Bash command the helper prints. For existing folders use the first quickstart command with `--until-notice` in place of `--claude`. This job exits after each notice. Run `TAKE` then `REARM` as above and verify mode `exit` against the new task. Check the cause of an exit without a notice before restarting. For [manual exchanges](../COMMUNICATION.md#manual-exchanges) replace `--after-state` with `--after <PROCESSED_BYTES>` and record entries through the notice count before re-arming.

## Optional Monitor for a short session

“Use Claude Code’s Monitor for the next 20 minutes in my shared SAMS folder, then stop.” For an explicit time window, follow the same startup checks and launch one [Monitor](https://code.claude.com/docs/en/tools-reference#monitor-tool) with the first [quickstart command](QUICKSTART.md#claude-code), omitting `--claude`. Set `timeout_ms` to the requested duration (1,200,000 for 20 minutes). The default is five minutes and the maximum is 30 minutes, or ten minutes for single-prompt `-p` runs.

Monitor delivers each `INBOX_CHANGED` line while the same watcher keeps running. Verify the task and owner. SAMS reports `mode=detection` and `wake=detection-only` because Claude Code handles the notifications. Honor pauses and run [routine checks](../PLAYBOOK.md#routine-checks) once per batch. Leave the task running between arrivals. Stop it with `TaskStop` on pause or handoff. At expiry Claude receives one notice. Confirm `stopped` and end the watch without automatic renewal. Use the [Background Bash cycle](#cycle) for open-ended monitoring.

## Session changes

With `--after-state`, [local file events](../COMMUNICATION.md#monitoring-and-tokens) wake the watcher on macOS. Shared folders and [synced folders](../SYNC.md) have a two-second fallback and [remote Git](../REMOTE.md#day-to-day-operation) adjusts its polling delay to activity. The waiter exits after a batch. Verify both jobs after a clear or interruption.

| Event | Recovery |
|---|---|
| [`/clear`](https://code.claude.com/docs/en/commands) | The new conversation loses the prior instructions. Claude Code [keeps background jobs across a clear](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md#2172). Restore the exchange context with the [resume prompt](../../README.md#resume-after-a-restart). Check `/tasks` and match the live job to the root and recipient. |
| Manual or automatic compaction | The conversation continues. Verify the existing watcher and read the recovery note if context is missing. |
| Exit, then `--resume`, or start a fresh process | Claude Code [cleans up background jobs on exit](https://code.claude.com/docs/en/interactive-mode#background-bash-commands). A session left running in the background can still own the role. Confirm the handoff before taking over. |

Follow [resume monitoring](QUICKSTART.md#start). Reuse a matching live watcher owned by this session. If it already exited, inspect its result and restore monitoring after intake. Resolve an uncertain owner or intentional stop first.

## Limits

- Current watchers [exclude concurrent launches](../COMMUNICATION.md#monitoring-and-tokens) in initialized exchanges. Check for older jobs and deduplicate by message ID after any restart.
- Unattended runs (`-p`, Agent SDK, cloud) give background commands a time limit, so the watcher ends early and needs re-arming.
- Claude Code may stop background tasks under critical memory pressure once the session has been idle for 30 minutes ([background Bash commands](https://code.claude.com/docs/en/interactive-mode#background-bash-commands)). Follow startup again.
