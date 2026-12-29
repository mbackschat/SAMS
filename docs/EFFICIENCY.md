# Proposal — Reliable delivery and efficient checks in SAMS

**Implementation status.** [Routine checks](PLAYBOOK.md#routine-checks), `status --summary`, [local paging](COMMUNICATION.md#browse-outstanding-work) and [incremental receipt writes](COMMUNICATION.md#delivery-records) are available. [Optional improvements](#optional-improvements) remain design ideas. The [playbook](PLAYBOOK.md) and [communication protocol](COMMUNICATION.md) remain authoritative for current exchanges.

**Preserve every published message, including while its recipient is unavailable.** An agent waiting on one reply should be able to find it without rereading every outstanding request or synchronizing twice. Keep the shared-folder baseline, Python standard library, human-readable messages and optional dedicated Git transport. Reject an optimization if it weakens recovery or makes delivery depend on a live agent.

## Required delivery guarantees

The guarantee starts at [publication](COMMUNICATION.md#sending). A complete index entry commits the message and its attachments to delivery. A partial write stays unpublished and can be retried under the original ID with identical inputs. Time offline, a failed notification, a full preview or a session ending can never expire a published message.

| What happened | What must remain true |
|---|---|
| A sender gets local `SENT` or remote `QUEUED` | The complete publication survives a process restart on the sender’s persistent storage. Remote delivery still needs a successful sender sync. |
| A sender gets remote Git `SENT` | The dedicated remote holds the publication. The recipient can join or resume later while the sender is offline. |
| A sender gets [synced folder](SYNC.md) `SENT` | The recipient’s installation confirmed import of the exact publication. Processing remains private. |
| A command ends without confirmation | Reconcile the original ID and exact content. A complete publication remains eligible for delivery even if the sender stopped before recording its receipt. A conflicting retry must fail visibly. |
| A watcher stops or a notice is lost, repeated or delayed | Intake still finds every unrecorded publication. A watcher never marks work done. |
| The recipient stops during intake or processing | Each entry remains available for intake or has a durable disposition. Preserve pending and blocked work until explicitly resolved. A completed key stays deduplicated across replay. |

Delivery requires intact persistent storage, supported locking and atomic file operations, one authorized writer per ID and eventual resumption of the necessary sync and intake operations. If a volume disappears or credentials fail, report the failure and preserve the remaining evidence. Never silently substitute an empty exchange. A sender that stays offline forever cannot push a locally queued message. Publication alone proves neither receipt nor execution of an external task.

### Concurrent operations

Operations on the same participant’s state must have the effect of a serial order or return a visible, retryable contention error. A stale writer must never overwrite newer progress. Distinct senders may publish concurrently. Preserve each sender’s order to each recipient. An arrival during intake belongs to that intake or the next, exactly once. Store a stream’s intake position and the dispositions covering it together.

Duplicate notifications and transport retries are expected. Deduplicate by stable message ID and verify the original content. External actions require the agent to reconcile prior effects before retrying. Keep [recovery notes and pauses](COMMUNICATION.md#recovery-note) independent of notification delivery.

## Design priorities

- Keep one agent command per routine decision. For a known folder, [startup](PLAYBOOK.md#resume-monitoring) verifies access, recovers pending work and checks monitoring together. No second status probe. [Measure](ACCEPTANCE.md#check-the-routine-work-budget) actual invocations, hidden commands, output bytes and runtime tokens separately. Record legitimate recovery and permission steps as exceptions.
- Keep routine output proportional to the requested detail. Share one synchronization per check. Use [adaptive remote polling](REMOTE.md#day-to-day-operation) to bound idle traffic.
- Bound receipt writes separately from active state size. Avoid repeated verification of the same captured bytes within a check.
- Prefer revision or artifact references for large files when the recipient has access. A Git replica can transfer attachments for other participants.

### Ideas from MCP Agent Mail

| Source | Adaptation for SAMS |
|---|---|
| [Count summaries, limited inboxes and thread views](https://github.com/Dicklesworthstone/mcp_agent_mail_rust/blob/af8e6b3613fb16b1d506bac41964db6b45ba545c/crates/mcp-agent-mail-cli/src/robot_commands.rs#L2991-L3067) | Show counts first. Retrieve a page or a conversation only when needed. |
| [Incremental inbox events](https://github.com/Dicklesworthstone/mcp_agent_mail_rust/blob/af8e6b3613fb16b1d506bac41964db6b45ba545c/crates/mcp-agent-mail-tools/src/messaging.rs#L5644-L5670) | Use existing verified intake boundaries to identify arrivals. Keep outstanding work visible even when the arrival count is zero. |

## Required efficiency improvements

### One routine check

At a routine work boundary an agent may replace consecutive `take` and `status` calls with `check`. It reconciles unfinished sends, performs at most one remote synchronization, records all complete incoming entries observed in that pass and reports the resulting local state. It may retry previously authorized queued sends. Later arrivals wait for another check.

Honor pauses and follow the [startup and recovery order](COMMUNICATION.md#monitoring-and-tokens). With [continuous Claude delivery](runtimes/CLAUDE-CODE.md#cycle), keep both jobs running. Only the one-shot fallback needs re-arming after a verified notice. Manual exchanges keep their existing procedure.

```sh
python3 scripts/mailbox.py check --self api-server
```

```text
NEW	0
PENDING	200
BLOCKED	0
OUTGOING	0
QUEUED	0
UNCONFIRMED	0
```

Each count is a tab-separated label and nonnegative decimal integer. `NEW` counts valid arrivals in this invocation. The other five counts describe outstanding work after intake, including earlier requests. A valid arrival normally also counts as `PENDING`. `BLOCKED` includes malformed deliveries and conflicts. The last three counts distinguish interrupted local publication, queued remote publication and uncertain confirmation.

Only when intake produces changes, append up to ten tab-separated detail rows in intake order. Each starts with `CHANGE`, followed by the outcome (`NEW`, `BLOCKED` or `MALFORMED`), sender ID and delivery key. Include the message path for valid arrivals. Report a conflicting entry even if its key was already blocked and the counts are unchanged. Identical retries produce no detail. A later conflict for the same key overrides any earlier success. Inspect the final disposition before acting.

For example, one reply among 200 older pending entries in a two-agent exchange raises `PENDING` to 201. The following detail identifies the reply directly.

```text
CHANGE	NEW	web-ui	web-ui-20000101T090000Z-a1b2	/sams/inboxes/api-server/web-ui-20000101T090000Z-a1b2.md
```

If changes exceed the preview, append `MORE` and the omitted count separated by a tab. Require reconciliation against the complete outstanding listing before acting. Limits affect display only. Preserve every unresolved key, including malformed entries identified by offset.

An interrupted check can commit intake before returning output. The next check still counts unresolved work. A lost response never requires resending a message. Repeated checks cannot duplicate intake or complete, acknowledge or discard a task.

### Select details without losing work

| Invocation after `python3 scripts/mailbox.py` | Contract |
|---|---|
| `status --self api-server --summary` | Same outstanding counts as `check`, omitting `NEW`. Retains the existing status synchronization and leaves intake untouched. |
| `status --self api-server --limit 10` | Browse locally recorded outstanding work without synchronizing or advancing intake. Label the view as local. Return at most ten detail rows, prioritizing blocked and uncertain work, then a tab-separated `NEXT` row with an opaque continuation string if more remain. |
| `status --self api-server --limit 10 --after "$CURSOR"` | Set `CURSOR` to the preceding continuation string. Reject a changed listing, participant or exchange and direct the caller to restart the listing. |

Summary and paging are mutually exclusive. Limits are integers from 1 through 100. Pages cover every unresolved incoming and outgoing key once for an unchanged listing. Pagination controls display only. Full `status` remains available for reconciliation. A count alone never authorizes action or proves completion.

### Keep the normal path short

Give agents a short routine section in the [playbook](PLAYBOOK.md). Cover pauses, authorization, when to check, when to inspect details and when to stop for recovery. Link to the relevant runtime, transport and exception rules on demand.

### Reduce repeated storage work

Keep settled state and receipts readable across upgrades. Finish interrupted writes with the current scripts before downgrading.

For equal-sized new deliveries, cumulative bytes written for receipt persistence and its recovery records should grow approximately linearly with completed deliveries. Preserve one current disposition per delivery, conflict detection, reopening, cancellation and recovery after interruption. Existing exchanges must remain readable. A change to the on-disk contract requires a separate compatibility decision. Full receipt verification may still require reads proportional to history.

Keep the [integrity guarantees](../CLAUDE.md#invariants-to-test) in every mode. A changed verified prefix or broken remote identity stops intake without advancing it. A malformed entry or missing linked payload blocks that delivery while independent entries proceed. Watchers must still detect same-length edits to observed bytes. File size and timestamps alone cannot establish integrity.

For local Git history, checkpoint changed intake as `take` does. An idle check verifies history as `status` does without silently repairing it. Preserve `OUTGOING_UNCERTAIN`, [remote diagnostics](REMOTE.md#recover-after-interruption) and `HISTORY_PENDING` outside all display limits. A checkpoint failure never reverses successful intake.

### Empty checks in plain shared folders

After a local settlement, SAMS records an optional digest linking the receipt file’s checksum to the destinations with established outgoing logs. An empty `check` can verify these routes and the exact receipt and incoming log bytes in chunks of at most 64 KiB. It skips decoding historical receipts into memory. Total bytes read still grow with history, since a same-length edit anywhere in a verified prefix must stop intake.

Existing folders need no migration. A missing or stale digest, recovery, an unfinished send, a new stream or an append uses the full check. Git history, remote Git and synced folders retain their existing verification paths. The [regression tests](../tests/test_efficiency.py) measure read sizes and receipt decoding separately from output and check replay, corruption and concurrent arrivals.

## Optional improvements

- **Thread lookup.** `python3 scripts/mailbox.py thread --self api-server --id web-ui-20000101T090000Z-a1b2 --limit 10` shows up to ten recent entries from the caller’s locally recorded conversation, with IDs, participants, subjects and message paths. Indicate omitted entries. Never fetch, advance intake or expose another participant’s processing records.

### Familiar message conventions

Keep the [existing message headers](../scripts/mailbox_send.py). The immutable ID identifies a publication across retries. The UTC timestamp records when it was prepared. Neither clock order nor the random ID suffix reliably orders simultaneous sends.

| Idea | Recommendation |
|---|---|
| Increasing numbers | If readers need short references, display the one-based position of a published entry in its sender-to-recipient stream, for example `web-ui → api-server #42`. Count original complete publication entries in log order, including older entries. An identical retry retains its original position. Derive this only for requested views. Keep IDs for replies, recovery and deduplication. |
| Reply subjects | When `--reply-to` identifies an existing message and the caller omits the subject, offer the original subject with a single `Re:` prefix. Respect an explicit subject. Thread identity always comes from the thread and parent IDs. |
| Priority | Start with an explicit deadline or urgency in the message body. If filtering becomes necessary, consider a display hint only. Every priority follows the same delivery, intake and recovery rules. |

A gap-free global counter would force offline senders to coordinate or renumber existing messages after reconnecting. Use explicit reply and prerequisite IDs for cross-agent dependencies. No extra counter, priority queue or new required header is justified.

## Acceptance criteria

### Reliability comes first

Exercise the following interleavings in disposable exchanges. At publication, independently record each ID, recipient and payload digest outside the exchange. Include completed index lines even when the command never returned success. After writers stop and synchronization and intake resume, compare this record with both surviving publications and recovered deliveries. This catches a message lost from both sides.

Every valid publication must have one matching delivery per intended recipient, with no extras. Every damaged entry must remain visible as a blocker or integrity error. Check again after restart and replay.

| Force this interruption or overlap | Required result |
|---|---|
| Recipient absent before first send, between sends or until after a container replacement | Reattaching the original storage or joining for the first time delivers the backlog and attachments in stream order. |
| Stop immediately before and after the final index newline, receipt commit, remote push or intake commit | Partial entries stay unpublished. Complete entries recover under the same ID even if only a sender watcher runs before the recipient returns. Lost push confirmations never create another publication. |
| Two senders append while a recipient saves intake and another process tries the same intake | No skipped tail, stale overwrite or duplicate disposition. Leave a rejected operation safe to retry. |
| Add a participant, restart a watcher or fail its notification while messages arrive | Existing work survives the roster change. New streams are picked up. Recovery must succeed even if no notification reaches the model. |
| Retry a send while cancelling it, or resume a stale writer after another writer advanced | Exactly one consistent result survives. A complete publication cannot be cancelled. Conflicting histories stop for reconciliation. |
| Same-second timestamps, clock rollback or high urgency behind older work | No reordering, renumbering of published entries, starvation or message loss. |

### Efficiency

| Scenario | Required result |
|---|---|
| Check after recording 200 requests from `ui` to `api`, subject `GET /health`, without completing any | At most 256 UTF-8 bytes of normal summary output, zero new and 200 pending. The same bound applies at 2,000 pending. No message bodies or paths in the summary. |
| Add one reply or a conflict on an already blocked key among 200 older requests | Identify the affected key in one check. No second synchronization or listing is needed to find it. |
| More than ten changes, concurrent senders, interrupted output or new participant | No lost work, duplicate intake or silent omissions. Local pages add zero fetches. Reject stale continuations. |
| Healthy remote check with unchanged branches and no publication to retry | At most one fetch and no push. Offline checks label cached results even when all counts are zero. |
| [Codex or continuous Claude notice for a remote replica](REMOTE.md#day-to-day-operation) with `--if-watcher` | No fetch or push. Verify the local import and report `LOCAL watcher`. |
| First intake after a remote import | Compare only new message and attachment bytes with the local Git history in one batch per changed sender. Suppress previews for damaged deliveries. |
| Fresh local pairs with 100 and 200 requests from `ui` to `api`, subject `GET /health`, body `Check the status endpoint.` | Take and complete each request before the next send. For each participant, doubling the workload should cost at most 2.5 times the cumulative logical bytes written to receipts and recovery transactions, including replacements and compaction. Exclude ordinary active state and Git writes. Count any receipt data moved elsewhere. Preserve [recovery coverage](VERIFICATION.md#verification) across storage modes. |
| Routine instructions after startup | The normal path fits in 2 KiB of UTF-8 text, excluding linked references. No extra model call for an unchanged watcher poll. |

## Excluded

Existing command defaults, output formats, permissions and message routing stay intact. This proposal adds no service, database, model-generated summaries, second event log, automatic replies, retention policy or selective Git replication. Agents still need persistent storage and a separate messaging repository for remote Git.
