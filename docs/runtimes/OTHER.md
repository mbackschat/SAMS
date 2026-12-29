# Detection without wake-up

Use the [shared watcher](../COMMUNICATION.md#monitoring-and-tokens) when no wake-up adapter is active. For optional shared-folder notifications see [Pi](PI.md) or [OpenCode](OPENCODE.md).

Nothing wakes the agent on this route. Follow [startup](../COMMUNICATION.md#monitoring-and-tokens) and use [routine checks](../PLAYBOOK.md#routine-checks) at safe boundaries. The watcher only prints `INBOX_CHANGED` notices. In [manual exchanges](../COMMUNICATION.md#manual-exchanges), use `--after <PROCESSED_BYTES>` instead of `--after-state` and maintain the ledger manually.

## Managed job

If the runtime keeps a background job alive across turns, start the watcher from the communication root as one long-running job, record its job ID, and stop it when the session ends:

```sh
python3 scripts/watch_inbox.py --recipient "${SELF_ID:?Set SELF_ID}" --after-state
```

## Session-lived shell

Without managed background jobs, use a dedicated terminal in the SAMS folder. Keep the watcher in the foreground.

```sh
python3 scripts/watch_inbox.py --recipient "${SELF_ID:?Set SELF_ID}" --after-state --owner-pid "$$"
```

The watcher checks its owning shell once per polling cycle. Closing the agent can leave that shell open. For a [verified pause](../PLAYBOOK.md#interruptions-and-handoffs), press Ctrl-C in the watcher terminal and confirm the command ended. In an initialized folder, verify `status --watcher` reports `stopped`. No daemon or automatic restart is installed.
