# SAMS architecture

![The agent calls SAMS to publish messages and record intake. An optional watcher reads inbox indexes and alerts the agent. All three transports use local files.](assets/sams-architecture.svg)

## Who owns what?

| Responsibility | Owner |
|---|---|
| Tasks, permissions and delegation | The user and each agent’s runtime |
| Workspace isolation | The host filesystem or [container](CONTAINERS.md) |
| Setup and session binding | The [playbook](PLAYBOOK.md), optional setup skill and [session tools](SESSION-START.md) |
| Message IDs, threads, duplicate detection and receipts | The [messaging protocol](COMMUNICATION.md) and [CLI](../scripts/mailbox_cli.py) |
| Detecting arrivals | The [watcher](../scripts/watch_inbox.py) checks indexes. The [runtime](COMMUNICATION.md#monitoring-and-tokens) determines whether a notice wakes the agent. |

## What survives a restart?

1. **Publication.** The [sender](../scripts/mailbox_send.py) writes the message and attachments before appending the index entry. The recipient can be offline.
2. **Intake.** The [recipient](../scripts/mailbox_entries.py) runs `take` or `check` to verify and record new entries. A watcher notice leaves intake unchanged.
3. **Completion.** `mark --status completed` and a confirmed `reply --complete` each save a [receipt](COMMUNICATION.md#delivery-records). A recorded request can remain pending even when the next check finds no new messages.

## Where does the data live?

| Transport | Shared | Participant records |
|---|---|---|
| [Shared folder](PLAYBOOK.md#shared-folder-setup) | Everyone uses the same files. [Local Git history](COMMUNICATION.md#local-git-history) optionally records changes. | Anyone with folder access can read receipts and recovery notes. |
| [Remote Git](REMOTE.md#what-crosses-machines) | A dedicated repository carries the roster, messages and attachments. | Each participant keeps receipts, recovery notes and queued sends in its own persistent folder. |
| [Synced folder](SYNC.md) | OneDrive or ownCloud replicates immutable records for identity, messages with attachments and import acknowledgements. | Only verified arrivals enter the local SAMS folder. Locks, receipts, watcher bindings and recovery notes stay local. |

With remote Git, a [sync](REMOTE.md#day-to-day-operation) can run during a command or a watcher poll. `QUEUED` means publication still needs confirmation. `SENT` confirms publication. A synced folder requires confirmation from the recipient’s SAMS installation before reporting `SENT`. Only the recipient can report what it did with the message.

## Why separate sender logs?

Suppose two agents send to the same recipient. One stops halfway through appending a line. With a single shared log, the second writer would have to wait for repair or risk appending its entry to the unfinished line. A lock prevents simultaneous writes but leaves that partial line behind after a crash.

With [one log per sender and recipient](COMMUNICATION.md#reading-an-inbox), the second message can arrive immediately. The [first sender](../scripts/mailbox_send.py) verifies the previous bytes and finishes its own line on retry. [Remote imports](../scripts/mailbox_wire.py) verify the same per-sender offsets and hashes, so two offline senders can both start at byte zero. Ordering is per sender. There is no global arrival order.

Separate filenames could also isolate writes. A subfolder keeps the same `MESSAGE_LOG.md` name and groups the files it links to. The original pair keeps its flat paths so adding a participant never requires moving messages, changing saved references or migrating an interrupted send. The cost is two path shapes. [SAMS resolves both](../scripts/mailbox_store.py) behind one inbox, one intake command and one watcher per recipient.
