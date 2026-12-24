# T3 Code shared-folder bridge (experimental)

Ask the agent in the intended T3 thread to join using the [playbook](../../docs/PLAYBOOK.md).
For example, “Join the shared SAMS folder /shared/team as green. Check manually. Wait for me to enable monitoring.”
Confirm the exchange, identity, allowed work and reply rules with the owner. Keep [explicit checks](../../docs/runtimes/OTHER.md)
available. This bridge does not install a skill or enable delivery by default.

## Start from a trusted terminal

Use a trusted checkout of this revision and a local shared folder with its matching
watcher scripts. Stop other monitors for this participant first. Do not run this
against a folder containing untrusted executables. Git remote and synced exchanges
are unsupported. Stop the bridge before changing participants, upgrading or handing off.

1. In the intended T3 profile, use `t3 thread list --project /path/to/project --json`
   to confirm the exact `projectId` and top-level `threadId` with the owner.
   Use the same environment for the [T3 MCP URL](https://t3.codes/docs/outside-agents).
   Confirm that the agent has access to the same absolute folder path.
2. Use an already trusted OAuth-capable stdio proxy for that endpoint, for example
   [mcp-remote](https://github.com/geelen/mcp-remote). Authorize only the access needed
   to read and message this thread. The proxy handles login and credential storage.
   Do not put secrets in arguments. Use a private terminal and a dedicated profile.
3. Run the following from the checkout with the four variables set to the verified values.
   All arguments after the thread ID form the proxy command. The initial connection
   and thread check have a two-minute deadline.

```sh
python3 -IB integrations/t3/watch.py "$FOLDER" green "$PROJECT_ID" "$THREAD_ID" \
  mcp-remote "$T3_MCP_URL" --transport http-only
```

Leave this process running. `Ready` means the initial T3 check passed and the
watcher registered. On each arrival the bridge checks the thread again and requests
`t3_thread_send` with `mode: queue`. It never calls the CLI question-answering path.
The notice contains the local check command and folder path, without subject or
payload. A model call may follow. `started` and `queued` only report T3 acceptance.
Verify intake and receipts independently.

Stop with Ctrl-C to pause. A stop between messages exits successfully. An interruption during delivery requires checking the thread and inbox before retrying. Queued notices may still arrive. The check command
rejects stale watcher generations. On disconnect, a pending question, target
mismatch or uncertain delivery, inspect the thread and check the mailbox manually
before restarting. Reconcile message IDs first. An unread batch may be announced
again on restart. Do not retry work automatically.

The bridge answers MCP keepalive pings even when no messages arrive. A ping does not trigger a model call or extend the watcher heartbeat deadline.

## Verification

`python3 -B -m unittest tests.test_t3` uses a real mailbox and a simulated
stdio peer based on T3 Code 0.1.17. No live T3 or OAuth verification yet.
Before relying on wake-up, follow the [runtime acceptance checks](../../docs/runtimes/CLI-SUPPORT.md#evidence-required-for-each-cli)
with a disposable profile and two threads. Verify two idle deliveries, a busy turn,
a pending question, pause, restart and handoff. Confirm that the second thread
gets no notices and the question remains unanswered.
