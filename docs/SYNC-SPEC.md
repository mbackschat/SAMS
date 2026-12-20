# Synced-folder transport specification

**Proposed contract.** This [proposal](SYNC-PROPOSAL.md) adds an optional transport. The [communication protocol](COMMUNICATION.md) governs authority, intake, replies and recovery. Existing modes retain their contracts.

## Setup and trust

1. The creator selects an exclusively allocated empty directory under one sync provider and a separate local bundle. Each participant binds one persistent bundle to one conversation fingerprint, one local transport path and one ID. Reject overlapping roots, path escapes and reusing a bundle for a different identity.
2. The creator publishes an immutable versioned manifest with a fresh exchange ID, creator and initial roster of at least two IDs. The fingerprint is the SHA-256 of its exact bytes. Give the owner pasteable invitations containing the assigned ID, fingerprint and shared folder reference. Each joiner supplies its own local path. Missing or mismatched manifests never trigger initialization. Pin the verified manifest locally. Resume interrupted setup, claims and additions from the original durable bytes. A retry must never mint a second identity.
3. Only the creator may extend membership. Each immutable addition binds the fingerprint, previous roster digest, next revision and new IDs. Require an unbroken chain without removal or reassignment. Wait for missing revisions before accepting new routes. Stop on competing revisions. A joiner receives the approved membership revision digest as well. Existing participants can exchange messages offline using their last verified roster.
4. Require one writer per ID. Each publishes a unique persistent installation ID bound to its participant and fingerprint. Wait for the matching declaration before importing its messages or acknowledgements. Stop affected routes on conflicting declarations. A replacement requires verified continuity from the latest complete bundle and permanent retirement of the former writer. Never resume from a stale backup. If continuity is uncertain, reconcile outstanding work with the owner and allocate a new ID or exchange. Separate replicas cannot enforce a distributed lock or detect an invisible concurrent writer. Where this trust assumption fails, decline this mode.

Folder access can expose every message, attachment and prior publication. Writers must trust each other. Fingerprints and checksums detect mix-ups and corruption. They cannot authenticate a malicious folder member. Keep scripts, credentials, private receipts, notes, watcher records, local paths and the optional material directory local. Treat incoming bytes as untrusted. Never execute synced files.

## Publication and import

| Record | Required semantics |
|---|---|
| Message | One immutable JSON file binds the format version, exchange fingerprint, writer, sender, recipient and the [SAMS envelope](../scripts/mailbox_wire.py) containing the original index line, prior byte offset and prefix digest, message and all attachments. Bind the complete bytes to a SHA-256 digest in the filename. |
| Route | Each sender → recipient pair advances independently by the previous index line’s encoded byte length. The first offset is zero. Only one message may occupy an offset. Message IDs remain stable across retries. |
| Acknowledgement | One immutable record per import binds the exact message digest, fingerprint, sender, recipient, recipient installation, offset and message ID. Only the recipient produces it. It discloses no task disposition. Never acknowledge an acknowledgement. |

Use short generated ASCII path components with safe prefixes, avoiding hidden files, device names, user filenames and case-only distinctions. Require portable attachment names or reject them before publication. Enforce size, count and path limits before accepting a send or extracting any incoming file. Reject links, traversal, ambiguous names, foreign identities and unsupported formats. Temporary files and provider conflict copies never count as publications.

**Atomic publication applies to ownCloud and OneDrive.** Stage each record outside the synced directory on the same filesystem. Finish, flush and close it before an atomic move to its final name without overwriting any existing file. If that guarantee is unavailable, stop and report the problem. Never fall back to copying into the final name. Atomicity covers local visibility only. Receivers must still verify the bytes and acknowledge import.

1. **Queue.** Persist the original ID, payloads and recoverable publication locally before reporting success. Export only complete publications into the pinned directory. On interruption retry identical bytes with the same ID. Preserve the local source while unconfirmed. If the local export vanishes, restore identical bytes only under a verified healthy binding. Preserve suspect copies. Never silently recreate a missing directory, accept a different manifest or interpret disappearance as success.
2. **Verify.** Read actual bytes. Check whole-file digest, route, ID, exact linked payload set and prior verified prefix. Treat placeholders, unavailable reads, torn copies and gaps as pending. Retry with bounded backoff. Surface persistent failures. A later offset waits for its predecessor. Keep slow cloud I/O outside participant and watcher locks. Bound outstanding reads and isolate stalled paths so local status and other routes can progress.
3. **Import.** Under local serialization, durably install all payloads before exposing the verified log entry. Persist the message digest and imported boundary. Reconcile interrupted writes against original bytes on restart. An identical replay produces one logical entry. A conflicting ID, offset, prior digest or changed accepted file blocks the affected route for owner reconciliation. Preserve evidence and never select a winner by timestamp.
4. **Confirm.** Publish the acknowledgement only after recoverable local import, independently of model intake. Repair missing acknowledgements from verified durable records after interruption or replay. The sender records confirmation only after checking all fields against its publication and pinned identities. Preserve confirmed history through late duplicates, missing files and restarts. No automated pruning or rollback.

Eventual delivery requires retained local records, both clients eventually replicating in both directions and both sides reconciling again. A missing final upload can look exactly like an idle receiver. Report the oldest queued age and last known issue even when the file is locally present. Keep the ID queued if replication cannot be established. Show an actionable warning for a persistent stall. Never create a new send to force synchronization.

## Agent-visible behavior

| Operation | Contract in this mode |
|---|---|
| `send`, `reply` | `QUEUED` with the original ID until a verified import acknowledgement permits `SENT`. A local sync-folder write cannot confirm delivery. Delivery can remain queued indefinitely while the peer is away. |
| `reply --complete` | Keep the request pending until confirmation. Repeat identical input with the reserved ID to finish, following [existing recovery](COMMUNICATION.md#sending). Surface the reserved reply ID on the next authorized check or recovery after confirmation. A watcher cannot complete work. |
| `status`, `take`, `check`, watcher | Reconcile eligible queued exports, incoming messages and acknowledgements. Only intake commands advance processing. Report known delays with `SYNC_PENDING` and integrity failures with `SYNC_BLOCKED`. An empty local backlog cannot establish remote freshness. |
| `status --sent` | Retain the bounded, local-only lookup with optional message ID. Keep recipient disposition `UNKNOWN` and append a separate transport field in this mode only, one of `QUEUED`, `IMPORTED` or `UNCONFIRMED` for unreadable confirmation state. Import says nothing about whether an agent read the message. |
| `status --watcher`, paged status, `mark`, `checkpoint` | Stay local. Preserve intentional pauses, session ownership and one watcher per bound recipient. |

Reconcile on startup and periodically even if file events are lost. Keep idle work bounded with incremental discovery and amortized reconciliation. Avoid repeated payload reads, model calls and wake-ups for waiting files, acknowledgement traffic or replay. Detect only verified new local log entries, following [watcher recovery](COMMUNICATION.md#monitoring-and-tokens). Provider delay and runtime wake-up remain separate.

## Acceptance

- On each machine, verify that the intended runtime can read the exact bytes of a new file from the other machine without manual intervention. A writable parent or visible filename is insufficient. Report persistent unavailability without changing the owner’s sync settings.
- Test atomic publication separately on ownCloud and OneDrive. Verify that the final name never exposes partial bytes, a collision preserves the original and a deferred upload remains unconfirmed.
- Exchange synthetic messages and binary attachments in both directions between distinct machines. Repeat with a third participant, a late addition, interrupted setup, different local paths and the same ID in a second conversation. Confirm no cross-delivery or private-state replication.
- Pause the client, stop the recipient, then reconnect. Simulate suffix placeholders, online-only files, access denial, disk exhaustion, missing final messages, late predecessors and torn bytes. Require zero premature acknowledgements, notices or blocked intake entries and eventual import once the exact bytes arrive.
- Interrupt before and after each durable transition, including import before acknowledgement and acknowledgement before sender confirmation. Replay messages and acknowledgements. Require exactly one logical import and no false completion.
- Inject wrong fingerprints, conflicting claims, invalid acknowledgements, reused offsets, renamed conflict copies, malformed envelopes and unsafe paths. Require visible failures without overwrites or unrelated route starvation. Never silently reinitialize after a deletion.
- Measure idle scans, backlog recovery, synchronization delay and notification delay separately. Test each supported OS and named client, including offline availability of new files and a stalled read alongside healthy traffic. A successful [file probe](SYNC-PROBE.md) covers only transfer prerequisites.
