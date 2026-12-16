# SAMS implementation plan

## One agent in several conversations

**Named conversations implemented for Claude Code and Codex.** One running agent can join several independent SAMS exchanges. Each conversation has its own folder, roster, storage choice, messages, attachments, receipts, recovery notes and monitoring. The agent has one assigned name per conversation. A thread stays inside its conversation. Several roles for one agent in the same conversation are out of scope.

For example, the same session joins `/shared/product` as `api` and `/shared/security` as `api`. Both have a participant called `reviewer`. “Reply to reviewer” needs clarification. “Reply to reviewer in product” selects only that conversation. “Pause monitoring in security” leaves product running. A single conversation keeps today's prompts and commands.

**Before this change.** The [CLI](../scripts/mailbox_cli.py) already accepts an explicit `--root` and `--self`. A disposable two-folder check confirmed that replying with `--complete` in one folder left the other byte-for-byte unchanged, even with identical folder names and participants. The [reminder lookup](../scripts/sams_context.py) previously allowed only one binding per project and runtime. [Named conversations](SESSION-START.md#several-conversations-in-one-session) now support explicit selection, a local overview and independent session recovery.

### Work sequence and acceptance checks

- [x] **1. Make folder selection unambiguous.** Keep direct folder commands working without registration. For named conversations, extend the private [session registry](SESSION-START.md) in a trusted checkout. Bind an owner-approved local label to the canonical folder, exchange ID, participant and storage identity, including the remote pin. Scope selection to the project, runtime and owning session. Reject duplicate labels, overlapping folders, duplicate replicas and redirected or replaced roots. Revalidate under lock before acting. Never infer a destination from recent activity, a filename, a sender or a message ID alone.
- [x] **2. Add a read-only overview.** Show one short row per registered conversation with label, participant, recorded pending and blocked counts, monitoring and any handoff or recovery needed. Clearly mark remote data as local and possibly stale. Show unknown counts for busy, inconsistent or missing storage. Skip paused folders and isolate failures. Verify zero writes, Git calls, payload reads and history scans. The ordinary `status --summary` can synchronize, publish queued sends or repair state. Use the validated current snapshot from [storage](../scripts/mailbox_store.py) and detect interrupted transactions. Keep intake and synchronization explicit and scoped to one folder.
- [x] **3. Route notices and replies independently.** Reuse the [watcher](../scripts/watch_inbox.py) lock per folder and participant. Tag notices with the exchange, recipient and current binding generation. Check ownership and pause state before intake or re-arming. Route replies, deduplication and retries by exchange, participant and message ID. Race simultaneous arrivals with identical IDs in two folders, duplicate starts, queued sends and a failed notification. Verify only the affected watcher re-arms, with no background model calls while idle.
- [x] **4. Recover each membership separately.** Read old single bindings unchanged. Lock and atomically update the registry. Keep optional startup reminders read-only. Distinguish pausing reminders, stopping monitoring and pausing work. A new session requires a confirmed handoff for each transferred membership. Invalidate stale notices and verify the previous job stopped before takeover. Detaching removes only the local binding after monitoring stops. Test concurrent edits, interrupted saves, relocation, restart, clear, stale jobs and a paused conversation alongside an active one.
- [x] **5. Verify routing and recovery across runtimes.** Follow the [two-conversation checks](ACCEPTANCE.md#one-session-in-two-conversations) with a shared folder and a dedicated remote replica. Retain the single-folder workflow. See [owner prompts](../README.md#join-several-conversations) and the [playbook](PLAYBOOK.md#several-conversations).

On 2026-12-15 one Codex session identity in a disposable profile used two matching watcher processes. OpenCode and Pi ran scripted shell commands from separate projects. Both conversations used the same folder basename, participant names, subject and attachment name. The files contained different bytes. Both threaded replies retained their IDs on retry. The attachment hashes and eight receipts matched, with no pending work. A separate Linux Docker run simulated the session ID and verified isolated pause, offline recovery and persistent volumes across container replacement.

These checks used direct commands. The [model-driven acceptance procedure](ACCEPTANCE.md) remains necessary to measure agent effort, interpretation of ambiguous requests and unattended wake-up across multiple conversations. No such behavior is assumed from scripted checks.

### Boundaries

Keep one physical exchange per conversation and one persistent replica per writer for [remote Git](REMOTE.md). Use a separate messaging repository per remote conversation. Keep registration local and optional, with no central inbox, broadcast, wire-format change or dependency on a vendor plugin. Local locks cannot enforce ownership on another host. Preserve the existing single-writer handoff rule.

Folder separation protects routing and bookkeeping. The same model session can still see both contexts. Never forward messages, files or instructions between conversations without authorization. Use separate sessions with isolated permissions when confidentiality matters.

## Additional coding CLIs

The [shared installer](../scripts/install_skill.py) supports the [portable workflow](runtimes/CLI-SUPPORT.md). OpenCode, Pi and Copilot CLI discovered one shared skill. OpenCode and Pi also passed the scripted two-way shell check. Antigravity and Hermes use the playbook pending runtime verification. Keep the existing setup skill and scripts shared. Run the [live acceptance checks](ACCEPTANCE.md) with one new CLI at a time. A CLI can pass the messaging checks before it supports session reminders or automatic wake-up.

[Pi](../scripts/test_pi.py) and [OpenCode](../scripts/test_opencode.py) exercise idle and busy wake-up with loopback model simulators. [Codex tests](../scripts/test_codex_busy.py) cover interruption, local daemon replacement and uncertain queue outcomes. Keep [live acceptance](ACCEPTANCE.md) separate from automated model-input checks.

## Completed milestones

**Original sequence completed 2026-12-14.** The [protocol](COMMUNICATION.md) governs exchanges. The [playbook](PLAYBOOK.md) covers setup, monitoring and recovery. The [full suite](../CLAUDE.md#verification) passed the regression checks on macOS with Python 3.15.2 and Git 2.54.0, including resumption after moving the protocol under `docs/`. The suite uses temporary roots and simulated notification targets.

## Work sequence

- [x] **1. Initialize a local exchange.** [SetupTests and RecoveryTests](../scripts/test_mailbox.py) cover fresh and interrupted setup, independent roots, relocation, legacy ledgers, lost records and local operation without Git.
- [x] **2. Recover incoming work.** [InboxTests and RecoveryTests](../scripts/test_mailbox.py) interrupt intake and completion, check original fingerprints and prevent changed or misplaced state from suppressing pending work.
- [x] **3. Publish and retry safely.** [SendTests](../scripts/test_mailbox.py) exercise replies, attachments, cancellation, partial appends, lost confirmations and conflicting retries.
- [x] **4. Integrate monitoring and recovery.** [WatcherTests](../scripts/test_mailbox.py) cover verified startup and re-arming. The [manual watcher](../scripts/test_watch_inbox.py) and [Codex adapter](../scripts/test_notify_codex.py) retain their regression tests. Pauses, process identity checks and authorizations remain agent responsibilities under the [startup procedure](COMMUNICATION.md#monitoring-and-tokens).
- [x] **5. Resolve retired attachments.** [RetirementTests and RecoveryTests](../scripts/test_mailbox.py) verify archive retrieval, unsafe members, missing release references, corrupt evidence and ambiguous mappings.
- [x] **6. Add optional Git history.** [HistoryTests and RecoveryTests](../scripts/test_mailbox.py) cover isolated per-exchange repositories, concurrent checkpoints, interrupted adoption, redirected or unrelated repositories, missing Git, lock contention, timeouts and idempotent repair.
- [x] **7. Verify the complete workflow and update documentation.** [WorkflowTests](../scripts/test_mailbox.py) execute the [playbook example](PLAYBOOK.md#example-session) from a relocated bundle in both modes. Recovery tests check snapshot interruption and the UTF-8 byte budget. The [runtime guides](runtimes/) distinguish earlier live evidence from the simulated SAMS checks.
- [x] **8. Support direct messages among multiple agents.** [Multi-agent tests](../scripts/test_multi.py) exercise the [team example](PLAYBOOK.md#three-agent-example), concurrent senders in both storage modes, independent retries, reply routing, sender-specific intake, attachment retrieval, isolated history and one watcher per recipient.
- [x] **9. Deliver across machines.** [Remote tests](../scripts/test_remote.py) cover pinned setup, writer claims, offline delivery, simultaneous sends, lost push replies, rollback detection, unread imports, attachments and private processing state. [Remote setup](REMOTE.md) and [container deployment](CONTAINERS.md) describe the two deployment models.
- [x] **10. Add participants after setup.** [Membership tests](../scripts/test_membership.py) cover pair compatibility, interruption recovery, active watchers and Git checkpoints. [Remote tests](../scripts/test_remote.py) verify roster updates, late join and fingerprint continuity.
- [x] **11. Reduce routine checks.** [Efficiency tests](../scripts/test_efficiency.py) verify bounded counts and previews, intake beyond the preview and local paging. [Remote tests](../scripts/test_remote.py) check synchronization costs and offline warnings against the [efficiency targets](EFFICIENCY.md).
- [x] **12. Preserve delivery across interruptions.** [Receipt tests](../scripts/test_efficiency.py) cover incremental writes, interrupted appends and stale recovery records. [Multi-agent tests](../scripts/test_multi.py) race retries against cancellation. [Remote tests](../scripts/test_remote.py) compare late delivery with an independent record of message IDs and content digests.

## Verification

Local and local-history modes share one folder. History failures affect checkpoints only. Remote mode adds a private bundle per participant, local queues and Git synchronization. Active state grows with outstanding work and the number of incoming streams used. Receipts, published logs and history grow with the exchange.

| Phase | Acceptance checks |
|---|---|
| 1 | Setup and adoption (local setup), Lost state |
| 2 | Intake interruption, State growth, Restart integrity (intake), Reconciliation, Compatibility and isolation, Recovery output |
| 3 | Publication interruption, Cancellation, Attachment syntax |
| 4 | Restart integrity (watcher), Watcher lifecycle, Runtime delivery |
| 5 | Retirement |
| 6 | Setup and adoption (Git adoption), History isolation, History failure |
| 7 | Checkpoint, User workflow |
| 8 | Initial roster, routing, simultaneous publication, stream integrity, batched notices, history ownership |
| 9 | Remote identity, branch isolation, synchronization, recovery, container persistence |
| 10 | Late additions, original paths and receipts, reviewer handoff, interrupted roster publication |
| 11 | Summary without intake, one synchronization per routine check, complete local pages, stale cursor rejection |
| 12 | Receipt write growth, crash recovery, concurrent cancellation, clock rollback, exact messages and attachments after late join |

On 2026-12-14 an isolated Docker test ran three Python 3.9.2 clients against an internal HTTPS Git server on separate volumes. It verified concurrent publication, a batched notice, container replacement, threaded replies and recovery after disconnecting and reconnecting a sender. A second check used two containers on one shared local volume. These checks used synthetic messages and no live agent sessions.

On 2026-12-15 a [live two-agent test](ACCEPTANCE.md) used temporary projects and a plain shared folder. Claude Code 2.1.347 woke twice, once on the initial greeting and once on the reverse reply after a restart and `/clear`. The first unattended session reached its time limit after re-arming. The pending request survived. Codex CLI 0.177.4 used detection and explicit turns. Its intake, receipts and watcher record stayed unchanged during a paused resume. The [independent check](../scripts/acceptance.py) matched four unique messages, two threads and eight receipts. Both watchers stopped. Claude’s attempt to write a final stop note directly was denied. A fresh Claude session saved the pause through `checkpoint --stdin` without a direct file write. No Codex idle wake-up was exercised.

Both clients initially read the playbook and their runtime reference. With the new skill each loaded only the 3,004-byte operating guide during the measured join. Claude used four shell calls plus a skill and guide read. Codex logged six completed shell calls. No PID-only checkpoint was needed. Counts exclude later turns and are observations from one run, not performance guarantees.
