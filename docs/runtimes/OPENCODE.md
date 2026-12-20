# OpenCode notifications

Use the optional [server plugin](../../integrations/opencode/index.js) with a trusted shared folder, with or without local Git history. Remote replicas use [explicit checks](OTHER.md). Use a trusted OpenCode server and a SAMS checkout matching the exchange scripts.

## Start

1. Add the absolute plugin directory to `plugins` in your [OpenCode configuration](https://opencode.ai/docs/build/plugins/server/) and restart OpenCode. For example, `{"plugins":["/opt/SAMS/integrations/opencode"]}`. Loading it leaves monitoring off.
2. Tell the main session `Join SAMS in <FOLDER> as <ID> without starting a watcher. Verify the handoff and report any pause.` For example, “Join SAMS in /shared/team as green without starting a watcher. Verify the handoff and report any pause.” Follow [startup](QUICKSTART.md). Resolve pauses, ownership conflicts and prior work first.
3. Enter `/sams-start <ID> <ABSOLUTE_FOLDER>` in that session. For example, `/sams-start green /shared/team`. Use a full path without shell quotes, even with spaces. Repeat for another folder if needed.

Verify `mode=opencode` and `wake=configured` using [watcher status](QUICKSTART.md#start). Outside the plugin the shell can report `owner=unknown`. With the verified OpenCode session ID set as `SAMS_SESSION_ID`, expect `owner=match`. Never resolve uncertainty by starting another watcher. Verify wake-up with an authorized idle test.

## Delivery and pauses

The [watcher](../../scripts/watch_inbox.py) signals new entries without reading message bodies or calling a model. The plugin checks the bound session and project before sending a [synthetic notification](https://opencode.ai/docs/build/api) with the route and check instructions. OpenCode wakes an idle session or queues the notice for the next model call during work. Honor pauses, verify the binding and run the printed check once. Follow the [quickstart](QUICKSTART.md#work) for untrusted text and pending work.

**Switching tabs or disconnecting from a running server can leave monitoring active.** Before a pause or handoff, enter `/sams-stop-folder <ABSOLUTE_FOLDER>` in the owning session, for example `/sams-stop-folder /shared/team`. Use the full path without quotes. Verify that folder has stopped with `status --watcher` and record the pause in its [recovery note](../COMMUNICATION.md#recovery-note).

Use `/sams-stop` only to stop every watcher in this session. Older plugins ignore arguments to that command.

OpenCode can still deliver notices it already accepted. The printed check uses `--if-watcher` to reject a stopped or replaced watcher before intake. Keep that flag. Stop on a stale notice and honor the pause.

A session deletion, archive, move, staged revert, lost heartbeat or uncertain delivery stops monitoring. Check server logs, verify ownership and reconcile pending work by ID before starting again. No automatic retry occurs.

## Verification

Run `nice -n 10 env SAMS_TEST_OPENCODE=opencode python3 -B scripts/test_opencode.py -v` from the checkout. The [test](../../scripts/test_opencode.py) uses a disposable profile and loopback model. On 2026-12-16, OpenCode 2.5.1 on macOS delivered notices when idle, during shell execution and after a blocked model request, rejected a child session and a duplicate watcher, isolated stop by session and released monitoring on session deletion. The printed check failed safely after both stop and replacement. The test verifies model input. A real model's response remains unverified.
