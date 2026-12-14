# Claude Code single-notice watcher

Claude Code-only delivery for the [shared watcher](../COMMUNICATION.md#monitoring-and-tokens). Read this file only when your runtime is Claude Code.

Claude Code wakes an idle session when a [background command](https://code.claude.com/docs/en/tools-reference#background-commands) exits, not when it prints. In interactive local sessions such commands have no time limit and stop when the session ends. Claude Code therefore re-arms a watcher that exits after one notice, instead of keeping one running. No `--notify` hook is involved.

The manual workflow woke an idle Claude Code 2.1.323 session on 2026-11-13 against a temporary mailbox. SAMS state-based re-arming has automated coverage only. Busy-session delivery remains unverified.

## Cycle

1. Honor the snapshot and run intake per [startup](../COMMUNICATION.md#monitoring-and-tokens). Confirm no watcher for this communication root and `SELF_ID` is running, for example with `pgrep -fl watch_inbox.py`. Claude Code's wrapper shell repeats the arguments, so one watcher can appear twice.
2. Start it with Background Bash (`run_in_background`), using absolute paths so its arguments identify the root and ID. Replace the placeholders:

   ```sh
   python3 "<ROOT>/scripts/watch_inbox.py" --root "<ROOT>" --recipient "${SELF_ID:?Set SELF_ID}" --after-state --until-notice
   ```

3. After launch check `status` and reconcile prior work. At a safe boundary after exit 0, read the `INBOX_CHANGED`, `TAKE` and `REARM` lines. Honor pauses. Verify the printed paths and ID, run intake and re-arm with Background Bash before checking `status` and processing. One intake and re-arm covers every sender. An entry arriving between intake and re-arming triggers the next watcher immediately, including a first message from a new sender.
4. Exit 3 means the owner exited or the wait was interrupted without a notice. Check the stop reason before using the `REARM` command on stderr. On exit 1 inspect the log, state or delivery error before retrying. Exit 2 reports invalid arguments.

In [manual exchanges](../COMMUNICATION.md#manual-exchanges) replace `--after-state` with `--after <PROCESSED_BYTES>`. Exit 0 prints `NEXT`. Record entries through the notice count before running its re-arm command.

Polling uses no model tokens; each exit costs one turn.

Keep these steps separate on a notice. Between notices, use [routine checks](../PLAYBOOK.md#routine-checks) at safe work boundaries.

## Limits

- Claude Code does not restore background commands on `--resume`; re-arm at session start.
- Two watchers for the same root and ID cause duplicate wake-ups, not duplicate processing, provided the processing record is consulted.
- Unattended runs (`-p`, Agent SDK, cloud) give background commands a time limit, so the watcher ends early and needs re-arming.
- Claude Code may stop background tasks under critical memory pressure once the session has been idle for 30 minutes ([background Bash commands](https://code.claude.com/docs/en/interactive-mode#background-bash-commands)). Follow startup again.
