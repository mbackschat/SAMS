# Remote Git exchanges

Use a remote when agents cannot share a writable directory. Each participant runs the same SAMS scripts in its own persistent SAMS folder. Messages can cross machines, operating systems and [container boundaries](CONTAINERS.md). No SAMS server or shared checkout is needed.

## Create the exchange

Follow the [software and access checks](PLAYBOOK.md#software-and-access-preflight) before creating or joining. Use `doctor --remote` for connectivity and `join --participants` to verify the invited roster before publishing your writer branch.

1. Have the owner provision one **empty private Git repository** for this exchange with no initial commit, README or license. Never use the SAMS software repository, a project repository or a local history repository.
2. [Prepare a new folder](PLAYBOOK.md#prepare-a-new-folder) for each participant. Use Python 3.9+ and Git 2.29+ on macOS or Linux. Configure noninteractive access to that repository in each agent's environment with an SSH agent and known host key or an HTTPS credential helper. Keep credentials outside the SAMS folder. SAMS rejects HTTPS URLs with embedded credentials.
3. Agree on at least two initial participants. Additional IDs can [join later](#expand-the-roster). In its own SAMS folder the creator sets `SELF_ID` to its assigned ID, `SAMS_REMOTE` to the approved repository URL and the [`PARTICIPANTS` array](PLAYBOOK.md#2-create-or-join) to the full list of IDs. Each participant needs to read the exchange and publish its own branch. The creator also publishes `main`.

```sh
python3 scripts/mailbox.py init --self "${SELF_ID:?Set SELF_ID}" --participants "${PARTICIPANTS[@]}" --remote "${SAMS_REMOTE:?Set SAMS_REMOTE}"
```

The last field of `READY` is the exchange fingerprint, the full commit ID of the initial roster. Print one [complete invitation](PLAYBOOK.md#separate-machines-or-isolated-containers) per participant, including the verified SAMS software revision. The fingerprint identifies the exchange. It grants no permissions.

## Join from another machine

In a fresh local SAMS folder, set `SAMS_REMOTE` to the same repository and `SAMS_EXCHANGE` to the fingerprint received from the creator. Set `SELF_ID` to your assigned ID and [`PARTICIPANTS`](PLAYBOOK.md#2-create-or-join) to the full invited roster. The fingerprint stays fixed as people join. If the roster has changed, verify the new list before retrying.

```sh
python3 scripts/mailbox.py join --self "${SELF_ID:?Set SELF_ID}" --remote "${SAMS_REMOTE:?Set SAMS_REMOTE}" --exchange "${SAMS_EXCHANGE:?Set SAMS_EXCHANGE}" --participants "${PARTICIPANTS[@]}"
```

Check the roster, `remote` mode and fingerprint in `READY`. Follow the [startup procedure](COMMUNICATION.md#monitoring-and-tokens). One SAMS folder can act for exactly one ID. The creator can send to a listed participant before it joins. On a replacement machine, restore the original SAMS folder from a trusted copy, including all of `state/`, `inboxes/` and `material/`. An ID already claimed by another installation cannot be claimed again.

If initial setup is interrupted, repeat the same command in the same SAMS folder. To resume an established exchange, skip setup. Keep the same remote and existing IDs. Removing or renaming participants requires a separate exchange.

## Expand the roster

The creator sets `NEW_ID` to the approved ID and runs `python3 scripts/mailbox.py add --participants "${NEW_ID:?Set NEW_ID}"` in the original SAMS folder with the remote reachable. Supply several new IDs in one command if needed. The command publishes the expanded roster on `sams-roster`. It preserves `main`, its fingerprint and each existing writer branch. A failed or uncertain push can be retried with the same IDs. Wait for `READY` before handing off.

An incoming participant follows [join from another machine](#join-from-another-machine) with its new ID and the original fingerprint. Existing replicas learn additions on successful synchronization, including watcher polls. An offline agent must learn a new ID before it can queue messages to that ID.

The CLI permits changes only from the creator’s SAMS folder. Restrict writes to `main` and `sams-roster` to the creator at the Git host. Other clients check the pinned exchange, roster ancestry and preservation of existing IDs. They rely on the host for writer authorization. Repository access exposes earlier publications. See the [participant addition procedure](PLAYBOOK.md#add-a-participant-later).

## Day-to-day operation

Run the familiar commands from each agent’s own SAMS folder. SAMS performs Git operations internally. No manual checkout, pull, merge or push is needed.

The watcher syncs immediately on startup. It then varies the delay between Git operations based on activity in this replica.

| Time since startup, incoming notice or local receipt change | Wait after a successful sync |
|---|---|
| Under 30 seconds | 3 seconds |
| 30 seconds to under 2 minutes | 10 seconds |
| 2 minutes or more | 30 seconds |

Between successful syncs the watcher checks local receipt metadata every 3 seconds. A change, such as a send or completion, brings the next sync forward. SAMS still verifies the remote history. After a network failure the watcher waits 30 seconds before retrying. To keep Git traffic predictable, start the watcher with `--interval 30` or a longer fixed interval.

A sender cannot speed up an idle watcher on another machine. The first message can wait a full idle interval. Git, notification and agent processing add time. [Quiet scans](COMMUNICATION.md#monitoring-and-tokens) make no model calls.

| Operation | Remote behavior |
|---|---|
| `send`, `reply` | Publishes locally first and attempts to push outgoing messages. `SENT` confirms publication to the remote. `QUEUED` preserves the same ID while confirmation is outstanding. Neither proves receipt or completion. |
| [`reply --complete`](COMMUNICATION.md#sending) | After `QUEUED` keep the reply ID. Once Git is available, repeat the original command and identical input, even if the watcher published it. Require `SENT` for that reply and `MARKED` for the request. |
| `status --watcher` | Reads local watcher state without synchronizing. |
| [`status --sent`](COMMUNICATION.md#check-a-sent-message) | Shows `UNKNOWN` for recipient intake. Receipts stay on the recipient’s machine. No synchronization. |
| `take` | Synchronizes, records new messages and advances verified intake. Cached messages remain available while offline. |
| Regular `check` | Synchronizes once, records new messages and returns counts and a short preview. `SYNC_PENDING` means the results can be stale even with zero arrivals. |
| Codex or continuous Claude notice with `check --if-watcher` | Records verified local arrivals without another fetch or push. `LOCAL watcher` identifies the result. The next sync picks up later messages and retries queued sends. |
| `status` or `status --summary` | Retries synchronization and reports outstanding work and unconfirmed sends. Run `take` or `check` to record newly fetched messages. |
| [`status --limit N`](COMMUNICATION.md#browse-outstanding-work) | Pages through local work using the last recorded publication confirmations. Makes no network calls. |
| `mark`, `checkpoint` | Update only this participant’s local records and recovery note. To tell someone the outcome, send a reply. |
| Watcher with `--after-state` | Synchronizes before each poll, including the first. Retries previously authorized queued publications and detects new messages without advancing intake. Use the same [runtime guides](COMMUNICATION.md#monitoring-and-tokens). |

## Recover after interruption

At first intake SAMS checks each new message and attachment against the local Git commit that delivered it. An edited file appears as `BLOCKED` without a preview. Other valid messages remain available. Preserve the affected files, use `status` to identify the conflict and verify the originals before resolving it. If local Git history is missing or damaged, stop and recover the original replica.

SAMS announces imported messages only after saving the matching Git progress. If a local index has extra bytes after an interruption, restore connectivity and run a regular `check` to replay the import. If the bytes disagree with the remote history, stop and preserve both copies for investigation. Never trim the log by hand.

The recipient can be offline when you send. After remote confirmation, it can collect the message later even if the sender has stopped. Until then, keep the sender’s original volume and allow its watcher or a command to synchronize again.

If a sender stops after completing the local index entry but before saving its receipt, the sender’s next watcher poll, regular `check`, `take`, unpaged `status` or `send` recovers the publication under its original ID and attempts delivery. A partial entry stays unpublished. Preserve the original inputs and follow the `OUTGOING` procedure below.

| Signal | Action |
|---|---|
| `QUEUED` or `SYNC_PENDING` | Preserve the SAMS folder. Check network and credentials, then run `status`. The watcher also retries on later polls. A push may have succeeded even if its response was lost. Never create a new send to retry. |
| `UNCONFIRMED` | The local confirmation record could not be read. Restore Git access and check `status` again before assuming anything about delivery. |
| `SYNC_BLOCKED` or a remote integrity error | Stop and reconcile the configured URL, fingerprint, branch ownership and original files with the owner. Preserve the message ID. Never reset, force-push or recreate missing branches as a shortcut. |
| `OUTGOING` | Local publication was interrupted. Follow [send recovery](COMMUNICATION.md#sending). Only a verified unpublished local intention can be cancelled. A locally published `QUEUED` message can already be on the remote. |

## What crosses machines

The dedicated remote keeps the initial roster on immutable `main`, subsequent additions on `sams-roster` and one `sams/<ID>` branch per participant. Each branch adds immutable messages with their linked attachments. The recipient fetches Git objects, verifies the stream and installs files before publishing the local index. SAMS never checks out a remote tree. One participant owns each branch by convention. Use repository permissions to enforce ownership where available. Participants must trust the other repository writers.

Anyone with repository read access can inspect all messages, including attachments and older revisions. Use separate repositories for separate trust groups. Keep attachments small. They are encoded in the message and retained in Git history. Use durable external references for large artifacts.

SAMS keeps the transport repository under `state/exchange/transport.git`. Private recovery notes, receipts, disposition references, local paths and `material/` are excluded from automatic publication. A file under `material/` needs an explicit attachment or a separately accessible reference to reach another machine. The remote alone cannot restore a participant’s processing history.
