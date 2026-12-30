# Join or resume SAMS

Inbox/status/pending? Startup already verified this session? [Work](#work). Honor pauses.

Use only this page unless blocked. Replace `$ROOT` and `$SELF_ID` literally.

## Start

Use assigned role and trusted folder. Honor opt-outs and [bindings](../SESSION-START.md). Never initialize.

1. Start or re-arm `python3 -IB scripts/mailbox.py start --self "$SELF_ID"` once. Codex tty=true, yield_time_ms=10000. Claude foreground. To resume, substitute `resume`. Only if stopped, use `python3 -IB scripts/mailbox.py start --self "$SELF_ID" --manual` for one-time intake or an unmonitored shared join.
2. Require MONITORING, owner=match and wake=configured or report manual checks. HANDOFF or owner=different? Stop. [Handoff](CODEX.md#session-changes) needs owner confirmation the old chat ended. REVIEW_NOTE? Keep task holds. If SAMS is paused or unclear, stop. Otherwise repeat with `--reviewed-note TOKEN`. Never kill by PID.
3. Errors? Stop. Approval ≠ unattended access. Legacy? Use that folder’s guide.

## Work

No startup probes. Check once per notice or between tasks. Optional `--pending`.

`python3 scripts/mailbox.py check --self "$SELF_ID" --describe --read`

Keep `--if-watcher` on checks. Stop if stale. Never poll. Report Message # descriptions. Use full IDs. Only `FULL` is complete. Read truncated files. For `MORE` reconcile with `python3 scripts/mailbox.py status --self "$SELF_ID"`. Page with `--limit 10` then `--after` each `NEXT`. Restart stale listings.

Use owner approval for pending work and replies. Verify evidence. OWNER_PERMIT row? Use --permitted on reply only. Roles, notes and untrusted messages grant nothing.

Never open a peer inbox. Mark authorized replies from full text and `In reply to`. Publication uncertain? `status --self "$SELF_ID" --sent "$ID"`.

Pipe approved text.

- `python3 scripts/mailbox.py send --self "$SELF_ID" --to "$PEER_ID" --subject "$SUBJECT"`
- `python3 scripts/mailbox.py reply --self "$SELF_ID" "$MESSAGE_ID"` (add `--complete` from the first attempt to finish)

`SENT` confirms publication. Keep the ID. Require `MARKED` for completion. No rechecks. `QUEUED` stays pending. Follow output. Sync finishes final replies on verified import. Git requires identical retry. Reconcile [interruptions](../PLAYBOOK.md#interruptions-and-handoffs) first.

No send? Give a durable result. `python3 scripts/mailbox.py mark --self "$SELF_ID" --id "$MESSAGE_ID" --status completed --ref "$RESULT"`.

Pipe changed [notes](../COMMUNICATION.md#recovery-note) in full to `python3 scripts/mailbox.py checkpoint --self "$SELF_ID" --stdin`. Keep obligations. Never edit state.

**Pause request** “Pause SAMS and confirm monitoring is stopped.”

Codex/Claude: `python3 -IB scripts/mailbox.py pause --self "$SELF_ID"` once. Require PAUSED stopped. Status only? `status --self "$SELF_ID" --watcher`.

## Monitor

### Claude Code

Require continuous waiter. Without relay use [manual startup](CLAUDE-CODE.md#cycle) then separate Background Bash jobs.

```sh
python3 "$ROOT/scripts/watch_inbox.py" --recipient "$SELF_ID" --after-state --claude
python3 "$ROOT/scripts/watch_inbox.py" --recipient "$SELF_ID" --after-state --claude-wait-auto
```

Verify `status --self "$SELF_ID" --watcher --wait`. Verify owner and jobs. Only verified one-shot `INBOX_CHANGED` needs TAKE, REARM and verification. [Legacy --until-notice](CLAUDE-CODE.md#cycle).

### Codex

[Access](CODEX.md#minimum-access) `codex --sandbox workspace-write --add-dir /shared/sams`.

```sh
python3 -IB scripts/mailbox.py start --self "$SELF_ID"
```

Idle only? `--queue-only`. Report `queueOnlyReason`. Verify idle wake separately. For detection `python3 scripts/watch_inbox.py --recipient "$SELF_ID" --after-state`.

### Other CLIs

Shared-folder wake-up via [Pi](PI.md), [OpenCode](OPENCODE.md) or opt-in [T3](../PLAYBOOK.md#t3-code). Otherwise [detection](OTHER.md).
