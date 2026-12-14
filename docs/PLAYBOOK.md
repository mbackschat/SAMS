# SAMS agent setup playbook

Use this playbook to create, join or resume a Simple Agent Messaging System exchange. [COMMUNICATION.md](COMMUNICATION.md) governs the exchange. Reading these instructions during software maintenance does not start a session.

## Owner prompts

Give the first agent the **create** prompt. After it reports `READY`, give the second agent the **join** prompt. Substitute the absolute path and both IDs. Assign project work separately.

**Create**

```text
Follow /Users/dev/sams/docs/PLAYBOOK.md. Create a local exchange in that bundle.
SELF_ID=web-ui
PEER_ID=api-server
Start monitoring and report readiness. Do not send a test message.
```

**Join or resume**

```text
Follow /Users/dev/sams/docs/PLAYBOOK.md. Join the existing exchange in that bundle.
SELF_ID=api-server
PEER_ID=web-ui
Honor recorded pauses. Start or reuse monitoring and report readiness.
```

For private version history, change “local exchange” to “Git-enabled exchange” in the create prompt. For a replacement session, keep the departing agent's IDs in the same order. Separately authorize any Codex notification target and any [round-trip test](#optional-round-trip-test).

## 1. Check the bundle

1. Read the adjacent [communication rules](COMMUNICATION.md). Run every command from the bundle root, one level above `docs/`. For the prompts above this is `/Users/dev/sams/`. Both participants must access the same writable local directory, even when working in different projects.
2. Set the shell variables `SELF_ID` and `PEER_ID` from the owner prompt in each shell. Validate [both IDs](COMMUNICATION.md#parameters-and-location). Never infer them from folder names. Confirm no other session is sending as you.
3. Check Python 3.9 or later on macOS or Linux. Verify the CLI and watcher load. For Git setup also check `git --version`.

```sh
python3 --version
python3 scripts/mailbox.py --help
python3 scripts/watch_inbox.py --help
```

## 2. Create or join

**Creator only.** Use a fresh [bundle copy](../README.md#reuse-or-relocate) for each collaboration. Run exactly one setup command. Local mode is the default and needs no Git.

```sh
python3 scripts/mailbox.py init --participants "${SELF_ID:?Set SELF_ID}" "${PEER_ID:?Set PEER_ID}"
```

For an explicitly requested Git exchange use this command instead.

```sh
python3 scripts/mailbox.py init --participants "${SELF_ID:?Set SELF_ID}" "${PEER_ID:?Set PEER_ID}" --storage git
```

Verify `READY`, the pair in sorted order and the requested mode. SAMS manages a [separate bare repository](../README.md#optional-git-history) per exchange. Never use the SAMS software repository for messaging. Enabling Git on an existing local exchange requires an authorized, idle exchange.

**Joining or resuming.** Skip initialization. Check `state/exchange/config.json` for the expected pair and storage mode. For a known [manual exchange](COMMUNICATION.md#manual-exchanges), follow the manual procedure instead. If setup is incomplete or an established file is missing, preserve the files and report the discrepancy.

## 3. Start monitoring

**Read your own `state/<SELF_ID>.md` first.** Honor any pause or intentional stop before intake or launch. Run intake and check for errors.

```sh
python3 scripts/mailbox.py take --self "${SELF_ID:?Set SELF_ID}"
```

Check the recorded job against its live arguments, root, recipient and delivery binding. Reuse a match or launch one watcher with `--after-state` using your runtime's guide. Resolve an ambiguous identity before replacing or stopping a process.

| Runtime | What to verify |
|---|---|
| [Codex](runtimes/CODEX.md) | Verify the authorized thread UUID, managed job and PID. Without an authorized target, use detection alone and report the limitation. |
| [Claude Code](runtimes/CLAUDE-CODE.md) | Use Background Bash. After a notice, take and re-arm before processing. |
| [Other](runtimes/OTHER.md) | Verify the managed job or session-lived shell. Check manually at safe boundaries. |

After launch, check outstanding work even when intake found nothing.

```sh
python3 scripts/mailbox.py status --self "${SELF_ID:?Set SELF_ID}"
```

Reconcile prior effects before retrying. Save watcher details and unresolved obligations in your [recovery note](../README.md#recovery-note). Report the absolute root, IDs, storage mode, watcher status, intake boundary, pending and blocked counts, unfinished sends and any history warning. Distinguish a running watcher from verified idle delivery.

## Optional round-trip test

Run only when the owner authorizes one request and one reply between these participants. The entries remain in the exchange. For an offline rehearsal use the [disposable example](../README.md#example-session).

1. With both sides ready, the initiator sends once and records the ID from `SENT`.

   ```sh
   printf '%s\n' 'Please reply once to confirm SAMS delivery.' |
     python3 scripts/mailbox.py send --self "$SELF_ID" --to "$PEER_ID" --subject 'SAMS delivery check'
   ```

2. The peer follows [startup and intake](#3-start-monitoring), checks the sender and request body, and sets `REQUEST_ID` to that exact incoming ID. Reply once and use the returned reply ID as `REPLY_ID`.

   ```sh
   printf '%s\n' 'SAMS delivery confirmed. No reply needed.' |
     python3 scripts/mailbox.py send --self "$SELF_ID" --to "$PEER_ID" --subject 'Re: SAMS delivery check' --reply-to "${REQUEST_ID:?Set REQUEST_ID}"
   ```

3. The peer records completion. The initiator takes the reply, verifies its thread and sets `REPLY_ID` from the received entry before recording completion.

   | Who | Command |
   |---|---|
   | Peer | `python3 scripts/mailbox.py mark --self "$SELF_ID" --id "$REQUEST_ID" --status completed --ref "$REPLY_ID"` |
   | Initiator | `python3 scripts/mailbox.py mark --self "$SELF_ID" --id "$REPLY_ID" --status completed --ref "Round trip verified"` |

4. Both participants repeat intake and status. Neither test ID should reappear as new or outstanding. Preserve unrelated work. Report idle wake-up only for a session that actually received a notice while idle. Never resend merely to test deduplication.

## 4. Recover, relocate or close

| Situation | Action |
|---|---|
| Interrupted send or history warning | Follow [troubleshooting](../README.md#troubleshooting). Reuse the original send ID. Repair history separately. |
| Session replacement | Save the recovery note and stop the departing session's verified watcher. Resume with the same IDs from [step 2](#2-create-or-join). |
| Relocation | Stop both writers and watchers, [move the entire bundle](../README.md#reuse-or-relocate) and update both prompts. Resume from the new root. |
| Closure | Reconcile open obligations, stop the verified watchers and preserve durable decisions and replay inputs. Follow [release and teardown rules](COMMUNICATION.md#exchange-material). Closing does not authorize deletion. |
