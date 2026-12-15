# SAMS architecture

![The agent calls SAMS to publish messages and record intake. An optional watcher reads inbox indexes and alerts the agent. Both delivery modes use local files.](assets/sams-architecture.svg)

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

With remote Git, a [sync](REMOTE.md#day-to-day-operation) can run during a command or a watcher poll. `QUEUED` means publication still needs confirmation. `SENT` confirms publication. Only the recipient can report what it did with the message.
