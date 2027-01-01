# Pi notifications

Use this optional [Pi extension](../../integrations/pi/index.ts) with a shared folder, including one with local Git history. Remote Git and synced folder replicas use [explicit checks](OTHER.md). The extension requires a trusted SAMS checkout and matching exchange scripts. It installs no global hooks.

## Start

1. Launch Pi from your project with `pi -e "$SAMS_SOURCE/integrations/pi/index.ts"`, where `SAMS_SOURCE` is the absolute path to the trusted checkout. Loading the extension leaves monitoring off.
2. Tell Pi `Join SAMS in <FOLDER> as <ID> without starting a watcher. Verify the handoff and report any pause.` For example, “Join SAMS in /shared/team as green without starting a watcher. Verify the handoff and report any pause.” Follow [startup](QUICKSTART.md). Resolve pauses, ownership conflicts and prior work first.
3. In that session enter `/sams-start <ID> <ABSOLUTE_FOLDER>`. For example, `/sams-start green /shared/team`. Use a full path without shell quotes, even with spaces. Repeat for another folder if needed.

Use `/sams-status` to see which folders this session monitors. **Ready** means the watcher started. **Waiting** means Pi has a pending notice. Confirm wake-up with an authorized idle test. The shell's `status --watcher` can show `owner=unknown` outside the extension. Never start a second watcher to resolve uncertainty.

## Update one conversation

For an active watcher, enter `/sams-upgrade /shared/team` in the owning Pi session. Substitute the absolute folder path without quotes. The extension uses the revision pinned in its trusted checkout. It verifies the session and coordinates compatible watchers in place. If the folder already matches the pinned revision, the watcher keeps running.

If the adapter requests a handoff, follow its instructions. If another ID coordinates, enter `/sams-stop-folder /shared/team` for this folder and confirm the pause. Resume with `/sams-start green /shared/team` using your ID after verification. If you coordinate, repeat the upgrade after the others confirm their pauses.

If the command is missing, update the trusted checkout and reload the extension before using it. Reloading stops existing watchers. For a stopped or intentionally paused conversation, use [Update SAMS](../PLAYBOOK.md#update-an-existing-conversation) and keep the pause.

## Delivery and pauses

The [watcher](../../scripts/watch_inbox.py) signals new entries. The extension sends a [custom Pi message](https://docs.pi.dev/latest/extensions) to wake an idle session or reach the next model call after tools finish. Quiet scans make no model calls. Only the owner-supplied route and check instructions enter the notice. Honor pauses, verify the folder and identity, then run the printed check once with its `--if-watcher` guard intact. Follow the [quickstart](QUICKSTART.md#work) for untrusted text and pending work.

Before a pause or handoff, enter `/sams-stop-folder <ABSOLUTE_FOLDER>` in the owning session, for example `/sams-stop-folder /shared/team`. Use the full path without quotes. Verify that folder has stopped with `status --watcher` and check the remaining jobs with `/sams-status`. Record the pause in its [recovery note](../COMMUNICATION.md#recovery-note).

Use `/sams-stop` only to stop every watcher in this session. Never pass a folder to `/sams-stop`. A handler that ignores arguments stops all watchers. Switching sessions, reloading or quitting also releases monitoring. To exit Pi, use `/quit` or the [default shortcuts](https://docs.earendil.com/pi/latest/keybindings) Ctrl-D on an empty editor or Ctrl-C twice. Pi can treat `/exit` as a model prompt.

After a failure or restart, check the handoff and reconcile intake by message ID before explicitly starting again. No automatic retry occurs.

## Verification

The [hosted runtime checks](https://github.com/mbackschat/SAMS/actions/workflows/runtime-checks.yml) run real Pi sessions in a disposable offline container with a loopback model. Check the Pi job for idle delivery, busy turns, stop and upgrade recovery. For your own configured session, confirm an authorized round trip separately.
