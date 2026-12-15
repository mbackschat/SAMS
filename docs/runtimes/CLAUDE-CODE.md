# Claude Code single-notice watcher

Claude Code-only delivery for the [shared watcher](../COMMUNICATION.md#monitoring-and-tokens). Read this file only when your runtime is Claude Code.

Claude Code wakes an idle session when a [background command](https://code.claude.com/docs/en/tools-reference#background-commands) exits, not when it prints. In interactive local sessions such commands have no time limit and stop when the session ends. Claude Code therefore re-arms a watcher that exits after one notice, instead of keeping one running. No `--notify` hook is involved.

The manual workflow woke an idle Claude Code 2.1.323 session on 2026-11-13 against a temporary mailbox. On 2026-12-15 a disposable shared-folder test with Claude Code 2.1.347 verified idle delivery, state-based re-arming and a second wake after a restart and `/clear`. A disposable Claude Code 2.1.348 test collected two arrivals after a foreground command returned, including one sent after watcher exit. With the build in Background Bash, intake and re-arming both happened before the build finished.

Use Background Bash for long builds when possible. A foreground command can hold up the completion notice. After a blocking wait, check for a completed watcher and follow the cycle before starting more work.

## Cycle

1. Honor the snapshot and run intake per [startup](../COMMUNICATION.md#monitoring-and-tokens). Use `python3 scripts/mailbox.py status --self "$SELF_ID" --watcher`. Match a running job to `/tasks` and this session before reuse. Resolve unknown ownership first. SAMS tracks the new PID after every re-arm. Do not copy it into a recovery note.
2. Start it with Background Bash (`run_in_background`), using absolute paths so its arguments identify the root and ID. Replace the placeholders:

   ```sh
   python3 "<ROOT>/scripts/watch_inbox.py" --root "<ROOT>" --recipient "${SELF_ID:?Set SELF_ID}" --after-state --until-notice
   ```

3. After launch check `status` and reconcile prior work. At a safe boundary after exit 0, read the `INBOX_CHANGED`, `TAKE` and `REARM` lines. Honor pauses. Verify the printed paths and ID, run intake and re-arm with Background Bash before checking `status` and processing. One intake and re-arm covers every sender. An entry arriving between intake and re-arming triggers the next watcher immediately, including a first message from a new sender.
4. Verify the replacement in `/tasks` and `status --self "$SELF_ID" --watcher` (`running`, mode `exit`, correct session). Give the user one short update per batch, for example “Picked up two messages. The next watcher is running.” Explain once that “Completed” refers to the previous watcher. Report actual intake counts, blockers and pauses. If the replacement already exited, inspect its result and repeat the cycle as needed before claiming monitoring is active. Never send a SAMS acknowledgement just for this update.
5. Exit 3 means the owner exited or the wait was interrupted without a notice. Check the stop reason before using the `REARM` command on stderr. On exit 1 inspect the log, state or delivery error before retrying. Exit 2 reports invalid arguments.

In [manual exchanges](../COMMUNICATION.md#manual-exchanges) replace `--after-state` with `--after <PROCESSED_BYTES>`. Exit 0 prints `NEXT`. Record entries through the notice count before running its re-arm command.

Polling uses no model tokens; each exit costs one turn.

Keep these steps separate on a notice. Between notices, use [routine checks](../PLAYBOOK.md#routine-checks) at safe work boundaries.

## Optional Monitor for a short session

“Use Claude Code’s Monitor for the next 20 minutes in my shared SAMS folder, then stop.” For an explicit time window, follow the same startup checks and launch one [Monitor](https://code.claude.com/docs/en/tools-reference#monitor-tool) with the command in step 2, omitting `--until-notice`. Set `timeout_ms` to the requested duration (1,200,000 for 20 minutes). The default is five minutes and the maximum is 30 minutes, or ten minutes for single-prompt `-p` runs.

Monitor delivers each `INBOX_CHANGED` line while the same watcher keeps running. Verify the task and owner. SAMS reports `mode=detection` and `wake=detection-only` because Claude Code handles the notifications. Honor pauses and run [routine checks](../PLAYBOOK.md#routine-checks) once per batch. Leave the task running between arrivals. Stop it with `TaskStop` on pause or handoff. At expiry Claude receives one notice. Confirm `stopped` and end the watch without automatic renewal. Use the [Background Bash cycle](#cycle) for open-ended monitoring.

## Session changes

With `--after-state`, [local file events](../COMMUNICATION.md#monitoring-and-tokens) wake the watcher on macOS. Shared folders have a two-second fallback and remote Git uses a 30-second default. The Background Bash watcher exits after one batch of arrivals. Claude must start the next watcher, even if the previous one exited while the conversation was being cleared. The printed `TAKE` and `REARM` commands are instructions for Claude. They do not execute themselves.

| Event | Recovery |
|---|---|
| [`/clear`](https://code.claude.com/docs/en/commands) | The new conversation loses the prior instructions. Claude Code [keeps background jobs across a clear](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md#2172). Restore the exchange context with the [resume prompt](../../README.md#resume-after-a-restart). Check `/tasks` and match the live job to the root and recipient. |
| Manual or automatic compaction | The conversation continues. Verify the existing watcher and read the recovery note if context is missing. |
| Exit, then `--resume`, or start a fresh process | Claude Code [cleans up background jobs on exit](https://code.claude.com/docs/en/interactive-mode#background-bash-commands). A session left running in the background can still own the role. Confirm the handoff before taking over. |

Follow [resume monitoring](../PLAYBOOK.md#resume-monitoring). Reuse a matching live watcher owned by this session. If it already exited, inspect its result and restore monitoring after intake. Resolve an uncertain owner or intentional stop first.

## Limits

- Current watchers [exclude concurrent launches](../COMMUNICATION.md#monitoring-and-tokens) in initialized exchanges. Check for older jobs and deduplicate by message ID after any restart.
- Unattended runs (`-p`, Agent SDK, cloud) give background commands a time limit, so the watcher ends early and needs re-arming.
- Claude Code may stop background tasks under critical memory pressure once the session has been idle for 30 minutes ([background Bash commands](https://code.claude.com/docs/en/interactive-mode#background-bash-commands)). Follow startup again.
