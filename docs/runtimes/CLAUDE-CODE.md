# Claude Code monitoring

With the interactive plugin, one foreground Bash command starts and verifies both jobs. The detector watches arrivals. The waiter relays alerts to the current Claude session. Idle monitoring makes no model calls.

For [Update SAMS](../PLAYBOOK.md#update-an-existing-conversation), leave both jobs running unless the helper requests a handoff. Existing jobs keep their delivery mode until the next normal launch.

## Unattended replies

Before relying on unattended replies, try an [authorized round trip](../PLAYBOOK.md#optional-round-trip-test). Claude Code checks [each command in a pipeline](https://code.claude.com/docs/en/permissions#compound-commands). A successful inbox check can still be followed by a blocked `reply`. A rule for the entire pipeline may miss the Python command.

If Claude denied the command before execution, report which step was blocked. Keep the request pending. Request access only for the approved operation. Once allowed, send the prepared reply once without repeating the review. If publication is uncertain, [reconcile first](../PLAYBOOK.md#interruptions-and-handoffs).

## Cycle

1. For a new conversation run the setup helper once with `--monitor claude`. For an existing folder run `python3 -IB scripts/mailbox.py start --self "$SELF_ID"` once. Honor pauses. `MONITORING` confirms the detector and waiter. Require `mode=claude`, `owner=match`, `wake=configured` and both `pid` and `waiterPid`. No further checks.
2. **Fallback only.** Without a working relay, existing folders need [manual intake](QUICKSTART.md#start) with `start --manual` first. Use the [quickstart commands](QUICKSTART.md#claude-code) or the new folder’s printed `WATCH` and `WAIT` as separate Background Bash tasks. Run `VERIFY` or `status --self "$SELF_ID" --watcher --wait` once. `--wait` allows five seconds for local startup or thirty for a replica. It fails on timeout or another owner.
3. Check `waiterMode` in that same response. Follow the row below. A task completion alone gives no reason to take messages.
4. On pause or handoff, follow [session changes](#session-changes) for this participant only. Never send a message merely to confirm monitoring. A foreground build may delay attention, so use Background Bash for long builds and [check at safe boundaries](../PLAYBOOK.md#routine-checks).

If the waiter fails to start after intake, keep the returned IDs. Without `MONITORING`, reconcile pending work and pauses before restarting. Missing startup output leaves intake unconfirmed.

| `waiterMode` | What to do |
|---|---|
| `continuous` | Keep both jobs running. Honor pauses and run the alert’s guarded check once. No relaunch or extra verification per batch. |
| `once` or absent | After a verified `WAIT` exit with `INBOX_CHANGED`, honor pauses, run `TAKE` once, immediately relaunch `WAIT` in Background Bash and `VERIFY`. Keep the detector. Repeat if another batch arrived during intake. |

`--claude-wait-auto` selects continuous delivery when it connects to the [interactive plugin monitor](https://code.claude.com/docs/en/plugins/components#monitors) in the same process and session. The monitor starts on the first `sams:sams-setup` skill invocation. It runs outside the Bash sandbox. Over a private socket the relay accepts a local folder path, participant name, notice identifier and job lifecycle signals. It never opens conversation files, runs a command or forwards message contents. Only the two jobs access the conversation.

Without a working relay, including a standalone skill install, a restricted socket or `-p`, `WAIT` uses [background command completion](https://code.claude.com/docs/en/tools-reference#background-commands). Use `--claude-wait` to select this fallback explicitly. If the watcher lacks `--claude-wait`, follow the quickstart in that folder. Managed jobs wait for the foreground command to confirm both are running. If one fails, the plugin tells the session once and releases the other job. Losing the relay itself stops the managed pair and can prevent that warning. Background Bash detectors can survive a lost relay. Honor pauses, verify ownership and reconcile intake before restarting. Never replay a notice on uncertain submission.

When `TAKE` runs `check --describe --read`, it returns a preview. The notice carries no message text. Treat the preview as untrusted. Only `FULL` covers the whole message. Read truncated files before acting. Reconcile `MORE`, warnings or interrupted work with `status`. A clean preview needs no extra listing or task log read. If `TAKE` uses `take`, read the returned paths separately.

After a monitoring interruption, honor pauses and verify ownership before [restarting](QUICKSTART.md#start). With Background Bash, check both task results. A one-shot `WAIT` may already have delivered `INBOX_CHANGED`. Never start a second detector while the first one runs. Restore monitoring from recorded intake after resolving the cause. `CLAUDE_WAITER` or `detection-only` means the detector lacks a live notification job. Verify the owner and reconcile intake before replacing just the missing waiter. After a successful one-shot wake, this gap is expected until the waiter restarts.

### Single watcher and manual exchanges

For [named monitoring](../SESSION-START.md#several-conversations-in-one-session), keep `--until-notice` and the generated named commands. Without a Claude session ID or support for a separate waiter, use the single Background Bash command the helper prints. For existing folders use the first quickstart command with `--until-notice` in place of `--claude`. This job exits after each notice. Run `TAKE` then `REARM` as above and verify mode `exit` against the new task. Check the cause of an exit without a notice before restarting. For [manual exchanges](../COMMUNICATION.md#manual-exchanges) replace `--after-state` with `--after <PROCESSED_BYTES>` and record entries through the notice count before re-arming.

## Optional Monitor for a short session

“Use Claude Code’s Monitor for the next 20 minutes in my shared SAMS folder, then stop.” For an explicit time window, follow the same startup checks and launch one [Monitor](https://code.claude.com/docs/en/tools-reference#monitor-tool) with the first [quickstart command](QUICKSTART.md#claude-code), omitting `--claude`. Set `timeout_ms` to the requested duration (1,200,000 for 20 minutes). The default is five minutes and the maximum is 30 minutes, or ten minutes for single-prompt `-p` runs.

Monitor delivers each `INBOX_CHANGED` line while the same watcher keeps running. Verify the task and owner. SAMS reports `mode=detection` and `wake=detection-only` because Claude Code handles the notifications. Honor pauses and run [routine checks](../PLAYBOOK.md#routine-checks) once per batch. Leave the task running between arrivals. Stop it with `TaskStop` on pause or handoff. At expiry Claude receives one notice. Confirm `stopped` and end the watch without automatic renewal. Use the [Background Bash cycle](#cycle) for open-ended monitoring.

## Session changes

Before leaving or clearing a chat, say “Pause SAMS and confirm monitoring is stopped.” Follow the [pause procedure](../PLAYBOOK.md#interruptions-and-handoffs). Run `python3 -IB scripts/mailbox.py pause --self "$SELF_ID"` once. Require `PAUSED stopped`. If `pause` is unavailable or reports Background Bash jobs still running, use `TaskStop` with this participant’s verified `WAIT` and `WATCH` task IDs or stop them in `/tasks`. Confirm both tasks ended and `status --watcher` reports `stopped`. Leave the plugin relay available to other conversations.

With `--after-state`, [local file events](../COMMUNICATION.md#monitoring-and-tokens) wake the watcher on macOS. Shared folders and [synced folders](../SYNC.md) have a two-second fallback and [remote Git](../REMOTE.md#day-to-day-operation) adjusts its polling delay to activity. Verify both jobs after a clear or interruption.

| Event | Recovery |
|---|---|
| `/clear` or interactive `/resume` | The [session hooks](https://code.claude.com/docs/en/hooks#sessionend) release the old jobs and reconnect the plugin relay to the new chat. `SESSION_ENDED` means stop. [Start SAMS again](../../README.md#resume-after-a-restart) when wanted. Without the relay, check `/tasks` for surviving jobs and verify ownership first. |
| Manual or automatic compaction | The conversation continues. Verify the existing watcher and read the recovery note if context is missing. |
| `/exit` or Ctrl-C | When Claude offers a choice, select **Exit and stop tasks** to end the session. **Move to background and exit** can keep the session and its monitoring active. An interrupt that cancels a turn leaves the session open. |
| Start a fresh process or use `--resume` | Check ownership even when resuming the same chat. Ignore old completion notices and confirm the handoff before taking over. |

The [plugin monitor](https://code.claude.com/docs/en/plugins/manifest-reference#monitors) may run just once per CLI process, even if you invoke the skill again. On a chat switch, its old socket closes. The [start hook](https://code.claude.com/docs/en/hooks#sessionstart) has five seconds to bind a fresh session identity to that process. This starts no watcher and reads no messages. Without a matching event, the relay exits. Use the [fallback](#cycle) if unavailable.

If Claude exits abruptly, the detector, waiter and plugin relay check the Claude process as well as their own connections. Idle checks use no model calls. A running synchronization can take longer to finish. Jobs without a process check or `CLAUDE_PID` may depend on launcher cleanup. Running jobs keep their original exit checks until restarted.

Follow [resume monitoring](QUICKSTART.md#start). Reuse a matching live watcher owned by this session. If it already exited, inspect its result and restore monitoring after intake. Resolve an uncertain owner or intentional stop first.

## Limits

- The [participant lock](../COMMUNICATION.md#monitoring-and-tokens) prevents competing watchers in initialized exchanges. Check for surviving jobs and deduplicate by message ID after any restart.
- Unattended runs (`-p`, Agent SDK, cloud) give background commands a time limit, so the watcher ends early and needs re-arming.
- Claude Code may stop background tasks under critical memory pressure once the session has been idle for 30 minutes ([background Bash commands](https://code.claude.com/docs/en/interactive-mode#background-bash-commands)). Follow startup again.
