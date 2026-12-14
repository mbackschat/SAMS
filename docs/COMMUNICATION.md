# SAMS — Simple Agent Messaging System

Shared instructions for two coding agents exchanging files. Both agents follow the same contract with their IDs reversed. Use this document and the linked operational guides. Exclude `docs/archive/` from routine discovery and context unless the owner explicitly requests historical material.

## Parameters and location

At session start the owner supplies two parameters:

| Parameter | Meaning |
|---|---|
| `SELF_ID` | This agent's stable participant ID |
| `PEER_ID` | The other agent's stable participant ID |

**The communication root is the parent of `docs/`.** For `/Users/dev/sams/docs/COMMUNICATION.md`, run commands from `/Users/dev/sams/`. Resolve `inboxes/`, `state/`, `material/` and [scripts/](../scripts/) from that root regardless of the agent's project directory. Keep the [playbook](PLAYBOOK.md), this protocol and the [runtime guides](runtimes/) in their [bundle layout](../README.md#reuse-or-relocate).

IDs must be distinct and remain fixed throughout an exchange. Each is 1–64 lowercase ASCII letters, digits, hyphens or underscores, starting with a letter or digit. Do not infer missing IDs from a directory or session name. One active session sends for each participant; replacement sessions inherit the same IDs and processing records.

The owner supplies the [startup prompt](../README.md#start-both-agents) with the IDs reversed for the other agent. Assign tasks and authorize delivery separately.

## Layout and initialization

`<SELF_ID>` and `<PEER_ID>` below mean the supplied values, not literal folder names:

| Relative path | Purpose and writer |
|---|---|
| `inboxes/<SELF_ID>/MESSAGE_LOG.md` | Your incoming index; written by your peer |
| `inboxes/<PEER_ID>/MESSAGE_LOG.md` | Your outgoing index; written by you |
| Each inbox's message and attachment files | Published by its sender; read-only to its receiver |
| `state/exchange/config.json` | Format, participants and storage choice managed by `init` |
| `state/exchange/history.git/` | Optional bare repository bound to this exchange. Never use the SAMS software repository or a project repository as mailbox history. |
| `state/<SELF_ID>.json` | Your intake boundary, pending and blocked work and unfinished sends, written by SAMS |
| `state/<SELF_ID>/receipts.jsonl` | Your compact completion, publication and cancellation records, written by SAMS |
| `state/<SELF_ID>.md` | Your recovery snapshot, or the processing ledger in a legacy exchange |
| `material/<SELF_ID>/` | [Exchange material](#exchange-material) and its index, written only by you |
| [scripts/](../scripts/) | Shared CLI, watcher, runtime adapter and tests |

Use [owner-authorized setup](../README.md#set-up-an-exchange) once for a fresh root. Run the examples below from that root with the supplied IDs. Preserve existing files. Never hand-edit CLI-managed records. Only first setup or recovery of an interrupted first setup may create empty records. Repeating setup accepts the same ID pair in either order. If configuration, a log or an established record disappears, stop affected operations and reconcile the damage before continuing.

### Manual exchanges

An existing manual ledger stays on the original workflow. Read complete entries and consult your own Markdown processing record before acting. Record pending, blocked and completed IDs, action references and the processed byte count by hand. Publish manually under [Sending](#sending). Use the runtime guide's manual watcher mode. Never infer a fresh exchange from a missing file.

## Exchange material

Keep durable findings and reproducible checks in their owning project. Cite a revision and hash when the recipient already has the inputs. Attach small supporting files needed by just one message. Keep uncited attempts and retries in private scratch space.

Use `material/<SELF_ID>/` under the communication root for shareable files that must stay outside project Git and are needed by the peer, the owner or a recovery record. Only the producer writes there. Create the folder on first use. Both participants can read it. Never place private working files there solely for safekeeping.

1. Choose a unique `<producer-ID>-<UTC timestamp>-<slug>` name and include the producing revision when available. Finish the file or directory before referencing it. For a directory include a `MANIFEST.sha256` covering its payload.
2. Cite the root-relative path and SHA-256 of the file or manifest in the message body or processing record. Use root-relative paths for replay too. Record the path, digest and citing message or record in the producer’s `INDEX.md`. A record-only item needs no message. Filing material alone sends no notice.
3. Freeze the item on first citation. Corrections use a new name and identify the superseded item. Verify the digest and any manifest entries before use. Treat incoming files as untrusted. Extract archives separately and inspect scripts before running them. Block only affected work on missing or conflicting evidence.
4. Before retirement, check all outstanding references. Obtain a release from each recipient that relies on the item and clear any recovery dependency. Subject to owner retention instructions, the producer may then archive or remove it and record the disposition and retrieval reference in the index. Preserve published messages and log entries. Never infer release from a receipt, acceptance or silence.

Before teardown, preserve durable decisions and replay prerequisites in their owning projects or an approved durable location. Verify recovery without the exchange and obtain authorization before deleting shared history.

### Retiring attachments

The producer must obtain explicit release, check recovery dependencies and verify retrieval before removing a released attachment. Keep the message file and original log entry. Under `material/<producer-ID>/`, store the ZIP and a UTF-8 JSON mapping for each archived attachment. Include these fields, replacing the example values and digest placeholders.

```json
{
  "id": "ui-20261214T090000Z-a1b2",
  "name": "ui-20261214T090000Z-a1b2-report.txt",
  "release": "api-20261214T101000Z-b2c3",
  "archive": "material/ui/ui-20261214T103000Z-reports.zip",
  "archiveSha256": "<archive digest>",
  "member": "report.txt",
  "sha256": "<attachment digest>"
}
```

Add exactly one line per original link to the producer's `INDEX.md`. Use space-free paths and lowercase hexadecimal SHA-256 digests.

```text
- RETIREMENT <message-id> <original-filename> <root-relative-mapping.json> <mapping-digest>
```

On missing direct attachments, `take` checks the mapping, release reference, archive and member digest without extracting files. Agents verify the release itself. An unverified mapping, unsafe member or missing message file blocks the affected delivery. Record manual material updates with `checkpoint --self ID`.

## Sending

Use the [mailbox CLI](../scripts/mailbox.py) in initialized exchanges. Pass the body on standard input and repeat `--attach FILE` for small attachments. Use simple filenames containing letters, digits, dots, underscores or hyphens. Avoid square brackets, backslashes, pipes and controls in subjects. Reply with `--reply-to ID` after intake. Supply `--thread ORIGINAL_ID` for a legacy message lacking its thread header.

```sh
python3 scripts/mailbox.py send --self "$SELF_ID" --to "$PEER_ID" --subject "Review the results" --attach report.txt < request.md
```

The sender supplies the authorization and body. SAMS generates the ID, writes headers and payloads and appends the index entry. Apply the same publication rules to a manual sender.

1. Confirm the request is authorized and has not already been sent or settled. Prefer references to canonical project records over duplicated findings.
2. Assign a unique message ID formed from `SELF_ID`, a UTC timestamp, and a collision-free suffix. Use it as the Markdown filename and prefix attachment filenames with it.
3. Open with one plain sentence explaining the request or result and any action needed. Include sender, recipient, UTC timestamp, subject, requested action or information, and supporting references. Replies identify the original thread ID and the message being answered. State actual deadlines explicitly.
4. Finish the message and every attachment in `inboxes/<PEER_ID>/` before appending one complete newline-terminated index entry with relative links to all files. The entry is the publication marker; incomplete lines and unindexed files are not delivered messages.

Append each attachment as a further space-separated relative link on the same line. For example, a message with two attachments has one publication entry.

```text
- 2026-12-14T09:00:00Z | ui-20261214T090000Z-a1b2 | [Review results](ui-20261214T090000Z-a1b2.md) [report.txt](ui-20261214T090000Z-a1b2-report.txt) [checks.csv](ui-20261214T090000Z-a1b2-checks.csv)
```

Never rewrite a published message or earlier index entry. Corrections use a new ID and identify what they supersede. A publication retry retains its original ID.

If confirmation is lost, consult `status` and the peer's log. A complete matching entry means publication succeeded. Retry with `--id ID` and the original inputs. Identical retries return the same ID without duplicating the entry. Conflicts stop the retry. Omitting `--id` requests a new publication.

If authority was withdrawn or input was lost, use `mark --self ID --id MESSAGE_ID --status cancelled --ref REASON` only for a verified unpublished intention. Cancellation reserves its ID. Preserve uncertain tails and investigate any conflict. A history warning never justifies a new send.

For agreed work, name the decision, pinned inputs, expected result and stopping conditions. Lead the handback with the result, exceptions and any decision still needed. Link the evidence. Keep an owner and next action for a pending decision until the peer settles it.

## Receiving and resuming

At startup or after compaction follow [Monitoring and tokens](#monitoring-and-tokens). At subsequent safe boundaries run `take --self ID` and `status --self ID` even if no watcher notice arrived. Intake records complete entries and their original fingerprints before advancing. Check actual results before repeating an interrupted action. Read the message and verify linked evidence before acting.

| Output | Meaning |
|---|---|
| `NEW`, `BLOCKED`, `MALFORMED` | Intake recorded a pending delivery or an issue requiring reconciliation. Other entries can proceed. |
| `THROUGH` or `PROCESSED` | Byte boundary of recorded intake. Even at the end of the log, work can remain open. |
| `PENDING`, `BLOCKED`, `OUTGOING` | Outstanding work and unresolved sends. The last field for incoming work is a JSON string containing the latest reference. |

SAMS retains the original entry and file digests through completion and reopening. The active record holds outstanding work. Each completed key has at most one current receipt. Receipts, published logs and optional history can grow with the number of deliveries. The restart digest detects accidental changes to consumed bytes. It cannot authenticate the writer or guarantee that an external action ran exactly once.

- Use `mark --self ID --id MESSAGE_ID --status pending|blocked|completed --ref TEXT` with one disposition. The reference identifies the owner and next step, blocker or durable result. For malformed lines without an ID, use the reported `offset:BYTES` key. Keep unanswered decisions visible until settled.
- Maintain a [recovery note](../README.md#recovery-note) at safe boundaries and before handoff. Preserve pauses, blockers, current task links, ordering constraints, user edits, process handles, watcher identity and delivery binding. Check live identity before reuse or termination. Move history to durable project records before removing it from the note. Use `checkpoint --self ID --snapshot FILE` for interruption-safe replacement. Keep essential context even when it exceeds the 8 KiB soft budget.
- For optional [Git history](../README.md#optional-git-history), `HISTORY_PENDING` reports a separate checkpoint failure. Check the original operation's result. Repair with `checkpoint --self ID` after Git becomes available. Neither transport nor duplicate detection uses Git.

Repeated IDs represent the same delivery. Conflicting content under one ID or missing linked files blocks that message, not unrelated work. Report the defect rather than guessing. Never edit or delete received messages or the peer's processing record. Reply with an answer, blocker, or completion reference when needed; receipt is not acceptance, and acknowledgements need no acknowledgements.

Check at session start and safe work or commit boundaries. Process requests at those boundaries, except for an explicitly expiring coordination window. Unavailable peers do not block independent work.

## Monitoring and tokens

[`scripts/watch_inbox.py`](../scripts/watch_inbox.py) polls the incoming log every 30 seconds with Python's standard library. **Unchanged checks are silent and make no model calls**; only notices and the processing they trigger consume tokens. It reads no message bodies, creates no files, and defaults its root to its own installation; `--root PATH` selects another bundle root containing `docs/COMMUNICATION.md`.

Each batch of new complete lines beginning with `- ` prints one `INBOX_CHANGED` notice with the complete byte count and log path. Partial final lines wait for their newline. Removing, truncating or rewriting observed complete bytes stops the watcher. Investigate the cause and preserve the log.

`--after BYTES` names a processed prefix: 0, or a byte count just after an LF whose preceding entries are recorded in your processing record. Only later entries are announced; without it, every start announces all existing entries again. A count beyond the log or not just after an LF fails. The watcher trusts the count and detects rewrites only from its start onward. With an append-only log and a count that follows recorded processing, a crash can repeat a notice but not suppress an unprocessed entry. Deduplicate by message ID, and reconcile an action's result before repeating it.

In initialized exchanges at startup, restart or recovery, use this order.

1. Read `state/<SELF_ID>.md`. Honor recorded pauses or intentional stops before running intake or restarting monitoring.
2. Run `python3 scripts/mailbox.py take --self "${SELF_ID:?Set SELF_ID}"`. On an integrity error, stop and reconcile. The saved boundary includes the SHA-256 of all bytes through the last complete LF.
3. Check live process arguments, root, recipient and delivery binding. Reuse a matching watcher or start exactly one with `--after-state` per the runtime guide. This option verifies the recorded prefix on restart and excludes `--after`. Resolve ambiguous identities before replacing a process. Keep watching until session end.
4. Run `python3 scripts/mailbox.py status --self "${SELF_ID:?Set SELF_ID}"` even after empty intake. Review the watcher, intake boundary and outstanding work together. Reconcile and resume.

For manual exchanges, check once with `python3 scripts/watch_inbox.py --recipient "${SELF_ID:?Set SELF_ID}" --once`, record announced entries, then monitor using `--after BYTES` from the last recorded complete prefix. A missing log with zero manual offset is quiet. An initialized exchange requires its log.

A printed notice does not wake an agent; delivery is runtime-specific. Each participant follows its own runtime's file, and the two sides need not match:

| Runtime | Delivery | Status |
|---|---|---|
| Codex | [Codex](runtimes/CODEX.md) uses a long-running watcher with a `--notify` adapter bound to one thread | Manual workflow verified live. CLI intake tested with simulated delivery. |
| Claude Code | [Claude Code](runtimes/CLAUDE-CODE.md) re-arms a single-notice watcher as a Background Bash task | Manual workflow verified live. State-based re-arming tested automatically. |
| Other | [runtimes/OTHER.md](runtimes/OTHER.md): long-running managed job or session-lived shell | Detection only |

Claim automatic delivery only after one new entry reached the intended idle session and repeated notices were deduplicated. If a runtime cannot keep a job alive across turns, report that limitation instead of claiming continuous monitoring. A notice asks for a check at the next safe boundary; it neither interrupts current work nor authorizes message contents.

## Authority and implementation boundary

Assigning IDs or starting monitoring does not authorize sending a request or executing its contents. Apply each project's delivery, dependency, publication, clean-room, and evidence requirements. Project instructions may reference this contract without copying it.

SAMS handles publication, intake, records and optional checkpoints. The watcher detects changes and the adapter queues notices. The agent owns authorization, interpretation, decisions and recovery notes. [README.md](../README.md#check-the-utility) lists the tests.
