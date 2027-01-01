# T3 Code shared-folder bridge (experimental)

Use this optional bridge when an agent in T3 needs messages from an independent SAMS participant. T3 can already [coordinate its own threads](https://t3.codes/docs/subagents). You can also use [manual checks](../../docs/runtimes/OTHER.md).

See [review, integration and handoff scenarios](../../docs/T3.md). Run real T3 maintenance tests only in the [hosted runtime checks](../../.github/workflows/runtime-checks.yml).

## Connect one thread

Use a SAMS source checkout and shared folder on the same release (v1.18.0 or later). The bridge runs separately on macOS or Linux. Updating the skill alone does not install it. Use [the playbook](../../docs/PLAYBOOK.md#t3-code) to check manually while the bridge is offline.

1. Ask the agent in the target thread to [join](../../docs/PLAYBOOK.md) first. For example, “Join the shared SAMS folder /shared/team as green. Check manually until I enable monitoring.” Confirm the identity, allowed work and reply rules. Use a trusted local shared folder with matching scripts. Remote Git and synced folders are unsupported.
2. In the intended T3 profile, use `t3 thread list --project /path/to/project --json` to confirm the project ID and top-level thread ID. The bridge and agent need the same absolute folder path and write access. Stop other watchers for this participant.
3. Connect a trusted OAuth-capable stdio proxy to the [T3 MCP endpoint](https://t3.codes/docs/outside-agents) in that environment. Get its URL with `t3 mcp url` on the server machine. Start with a supervised thread and supervised client. Read-only access cannot send notices. Check both permission modes if reading succeeds and sending fails. Keep credentials out of arguments and use a dedicated profile.
4. Set the five variables below to the confirmed values. Run from a trusted source checkout and leave the process running. The example uses an existing [mcp-remote](https://github.com/geelen/mcp-remote) installation. Everything after the thread ID is the proxy command.

```sh
python3 -IB integrations/t3/watch.py "$FOLDER" "$SELF_ID" "$PROJECT_ID" "$THREAD_ID" \
  mcp-remote "$T3_MCP_URL" --transport http-only
```

## Verify and recover

- `Ready` confirms thread lookup and watcher registration. Verify an authorized round trip before relying on delivery. The bridge sends the folder path and guarded check command. Subject and body stay in SAMS until intake.
- `started` and `queued` confirm T3 acceptance. Busy threads receive the notice after their current turn. Keepalive pings cost no model calls. A notice may start one.
- Ctrl-C pauses monitoring. Stop before changing participants, replacing the bridge or handing off. Between deliveries you can stop cleanly as soon as `Ready`, `started` or `queued` appears. Queued notices may still arrive. Stale checks are rejected.
- If you interrupt startup or a delivery, the bridge exits with a warning. A disconnect, pending approval or target mismatch also stops the bridge. Resolve the cause, inspect the thread and reconcile message IDs before restarting. An unread batch can be announced again. Never repeat work solely because a notice reappeared.

## Test coverage

[Adapter tests](../../tests/test_t3.py) exercise a simulated peer. The [isolated trial](../../tests/t3/live.py) uses a real T3 server, local OAuth and a deterministic ACP agent. It exercises idle wake-up, busy queues, thread isolation, offline recovery and pending approvals. The test proxy is restricted to that disposable environment. Run the [acceptance checks](../../docs/runtimes/CLI-SUPPORT.md#evidence-required-for-each-cli) with your own provider and proxy before trusting unattended operation.
