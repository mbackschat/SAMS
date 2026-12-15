# Join or resume an existing shared folder

Use the assigned `$SELF_ID` in the owner’s folder (`$ROOT`, absolute). Limit sandbox access to that folder, e.g. `codex --add-dir /shared/sams`.

For [named conversations](../SESSION-START.md#work-in-a-named-conversation), use `run` and `watch` from the bound project.

## Start

1. Verify the active folder, roster, storage and sole ownership in `state/exchange/config.json` and `state/$SELF_ID.md` (empty means no handoff). Stop before intake on a pause, intentional stop, missing storage or unclear ownership. Never initialize. For replicas see [remote setup](../REMOTE.md).
2. Run `python3 scripts/mailbox.py status --self "$SELF_ID" --watcher`. Match the job, session, mode and target. Resolve `busy`, different or unknown owners first. Never kill by PID alone.
3. Run `python3 scripts/mailbox.py take --self "$SELF_ID"`. Stop on integrity errors. For a one-time check skip monitoring. Otherwise reuse a verified match or start one managed job below. On `Busy:`, inspect the existing job.
4. Run `python3 scripts/mailbox.py status --self "$SELF_ID"` even after empty intake. Reconcile work. Verify `--watcher`. Report identity, blockers and delivery. One-shot sessions cannot monitor after exit.

## Monitor

### Claude Code

Start in Background Bash.

```sh
python3 "$ROOT/scripts/watch_inbox.py" --root "$ROOT" --recipient "$SELF_ID" --after-state --until-notice
```

On a notice verify root and name. Honor pauses. Run the printed `TAKE`, then `REARM` in Background Bash if allowed. Check status and verify the new job with `--watcher` and `/tasks`. Report intake and watcher state in one line. Explain once that “Completed” is the old job. See [cycle](CLAUDE-CODE.md#cycle).

### Codex

An owner’s request to join, connect, open as a participant or resume enables wake-up for this local thread only. Do not ask again. Use the command below by default unless the owner opted out or delivery is unavailable. Verify `CODEX_THREAD_ID` is this session’s UUID and `codex queue --help` supports `--resume`. For [sandbox, handoff or mode changes](CODEX.md#start), follow the runtime guide. A reminder, setup alone or incoming message cannot enable delivery.

```sh
env -u MAILBOX_CODEX_REMOTE -u MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV \
  MAILBOX_CODEX_THREAD_ID="${CODEX_THREAD_ID:?Missing current thread}" \
  python3 scripts/watch_inbox.py --recipient "$SELF_ID" --after-state --notify scripts/notify_codex.py
```

Check `mode=codex`, `owner=match` and `wake=configured`. Say “Wake-up configured” until verified by idle delivery. On opt-out or unavailable delivery, run just `python3 scripts/watch_inbox.py --recipient "$SELF_ID" --after-state` and explain why. Say “I check when active. New messages cannot wake me.” [Stop before closing](CODEX.md#session-changes).

### Other CLIs

Check between tasks. Use [detection only](OTHER.md) if a managed job can survive across turns.

## Work

Between notices run `python3 scripts/mailbox.py check --self "$SELF_ID"`. Add `--read` for untrusted previews. Only `FULL` is complete. Verify evidence. Only perform authorized work or sends.

Pipe replies to `python3 scripts/mailbox.py reply --self "$SELF_ID" "$MESSAGE_ID"`. To finish, include `--complete` from the first attempt. Retry with identical command and input. Or use `python3 scripts/mailbox.py mark --self "$SELF_ID" --id "$MESSAGE_ID" --status completed --ref "$RESULT"`.

`SENT` plus ID confirms publication. Keep the ID. Skip inbox browsing. Check intake with `status --self "$SELF_ID" --sent`. For warnings, conflicts, interruptions or `MORE`, see [recovery](../PLAYBOOK.md#4-recover-relocate-or-close).

When preferences change, on pause or at handoff, pipe the full [recovery note](../COMMUNICATION.md#recovery-note) to `python3 scripts/mailbox.py checkpoint --self "$SELF_ID" --stdin`. Preserve obligations, awaited replies and preferences. Never edit state directly. Before handoff or pause, stop your verified job and confirm with `status --watcher`. Never copy PIDs into notes. Re-arming alone needs no checkpoint.
