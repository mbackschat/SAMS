# SAMS verification guide

Use this guide to reproduce the project’s checks. Find current [work items](../CLAUDE.md#work-items) in [Backlog.md](../backlog/).

## Running tests

Run from the repository root with Python 3.9+ and Git on macOS or Linux. The [test suite](../tests/) uses disposable folders. New conversations omit the tests and acceptance checkers.

```sh
nice -n 10 python3 -B -m unittest discover -s tests -t . -v
```

For one module, run `nice -n 10 python3 -B -m unittest tests.test_mailbox`. See [runtime checks](#additional-coding-clis) for optional integrations and [live acceptance](ACCEPTANCE.md) for two real sessions.

The [guide checks](../tests/test_portable_docs.py) read the [task board](../backlog/) directly in both local and hosted tests. They check that each open report points to an active task and that finished tasks have moved to `backlog/completed/`. No Backlog.md installation is needed for testing.

### Runtime trust and isolation

| What runs | Where to test |
|---|---|
| Unreviewed contributions, including their tests or installers | Use a disposable GitHub-hosted runner with a separately reviewed harness. Keep credentials, write access and personal files out. Never run the candidate workflow blindly. |
| Reviewed SAMS code, simulated peers and temporary storage | The ordinary local suite. A real CLI with a simulated model still counts as a real CLI. |
| Already installed Codex CLI and Claude Code | Explicit opt-in with disposable profiles or authorized [live acceptance](ACCEPTANCE.md). Never install an agent automatically. |
| Real Pi, OpenCode and other runtimes outside the local allowlist | GitHub-hosted runners only. Adding a local exception requires the owner's express approval. |
| Personal OneDrive or ownCloud accounts | Separately authorized [two-machine test](SYNC.md#verify-both-directions) with dedicated folders and synthetic data. |

The [hosted runtime checks](../.github/workflows/runtime-checks.yml) run full Python discovery in four groups and exercise Pi, OpenCode and T3 separately on relevant pushes and version tags. To repeat a check, choose **Actions → Hosted runtime checks → Run workflow** on a reviewed branch. Verify every job for the exact revision. Each runtime job verifies its download and runs one CLI as a non-root user in an offline container without host mounts. The [runtime guard](../tests/hosted_runtime.py) prevents accidental local launches. The workflow and container provide isolation.

The [T3 exercise](../tests/t3/live.py) uses a real server with a deterministic ACP agent and a local proxy. Check two idle deliveries, queueing while busy, recovery after a stop, a quiet control thread and an unanswered pending approval. A terminal interrupt must release the bridge, test proxy, watcher and lock while the server is still running. This leaves real model providers and third-party proxies for separate acceptance.

The [terminal tests](../tests/terminal_exit.py) check live process IDs and watcher locks before fixture teardown. Require Pi to release monitoring on quit and RPC disconnect. OpenCode must preserve the shared service’s watcher on client disconnect and release it on server shutdown. Test standalone exit separately.

On macOS, with explicit opt-in, run `nice -n 10 env SAMS_TEST_CODEX=1 python3 -B -m unittest -v tests.test_codex_terminal`. The [interactive Codex tests](../tests/test_codex_terminal.py) use disposable profiles and a loopback model. Verify the shell, guard and scanner disappear on idle exit, Ctrl-C and thread unload after `/clear`. Require the new chat to reject the old owner and a second monitored thread to remain unaffected. The test shortens only the disposable server’s unload delay. Repeat with the default delay when checking timing.

For [interactive Claude Code](../tests/test_claude_busy.py) on macOS, with explicit opt-in, run `nice -n 10 env SAMS_TEST_CLAUDE=1 python3 -B -m unittest -v tests.test_claude_busy`. Confirm **Exit and stop tasks**. Check the original shell and Python processes, the relay and the watcher lock before cleanup. Include abrupt process loss, `/clear` with and without the relay, interactive resume and two idle deliveries. [Owner-loss tests](../tests/test_claude_watch.py) keep the launcher alive and verify another session still receives messages.

## Maintenance regression checks

- [Check agent effort across workflows](ACCEPTANCE.md#check-agent-effort-across-workflows). Normal discovery exercises real SAMS commands and both trace formats offline. The [live runner](../tests/cli_trials.py) measures signed-in choices separately. Keep every attempt and identify the route the agent used.
- The [exchange rehearsal](../tests/test_operations.py) executes the skill’s command table in a temporary folder. It checks both marking forms against stored receipts and confirms the unselected request stays pending.
- [Check shortcut loading](../tests/test_codex_terminal.py). With Codex opt-in, verify both the plugin and the standalone project link supply one complete guide before any model action. [Trial checks](../tests/test_cli_trials.py) reject repeated guide reads with either client.

- After [refreshing the pins](../CLAUDE.md#releases) in a trusted, full checkout, run `nice -n 10 env SAMS_TEST_PINS=1 python3 -B -m unittest -v tests.test_rearm`. The [installed skill test](../tests/test_rearm.py) stages the previous revision from local Git objects. It tests fresh installation and upgrade with a pending message and a real watcher against a simulated queue. The installed skill has no Git history or download access.
- [Replay supervised restarts](ACCEPTANCE.md#replay-a-supervised-restart) with a stopped or surviving login job. Check the command budget and actual processes independently. Include the [denied foreground check](../tests/test_codex_busy.py) even when the watcher can write.
- [Upgrade a shared folder from one session](../tests/test_maintenance.py). Verify that every active watcher pauses between scans, keeps its owner and resumes automatically. Test simultaneous requests, stalled and replaced watchers, rollback, crash recovery, queued arrivals and the [transition from older watchers](../tests/test_upgrade.py).
- [Detect a stale setup skill](../tests/test_stale_skill.py) before replacing any files. Check current and older local installations without requesting network access.
- [Check portable Python launches](../tests/test_python_path.py) on macOS and Linux. Run [live watcher replacement tests](../tests/test_unattended.py) with `SAMS_TEST_ALT_PATH` pointing to a different `python3` minor version. Use Python 3.11+ on both sides for active delivery. Verify one submission, one intake and unchanged process IDs. Test [fallback and recovery](ACCEPTANCE.md#busy-delivery) separately.
- [Verify the Codex client](../tests/test_codex_client.py) offline against its [review record](../plugins/sams/vendor/README.md). Check a [missing or incompatible client](../tests/test_doctor.py), [idle-only fallback](../tests/test_codex_watch.py) and [automatic recovery](../tests/test_unattended.py). Preserve explicit opt-outs. Repeat the [busy-to-idle test](ACCEPTANCE.md#busy-delivery) with the installed Codex CLI only after opt-in.

For each release verify the full suite, runtime integrations, upgrades from earlier revisions and the published installation files.

## One agent in several conversations

**Named conversations for Claude Code and Codex.** One running agent can join several independent SAMS exchanges. Each conversation has its own folder, roster, storage choice, messages, attachments, receipts, recovery notes and monitoring. The agent has one assigned name per conversation. A thread stays inside its conversation. Several roles for one agent in the same conversation are out of scope.

For example, the same session joins `/shared/product` as `api` and `/shared/security` as `api`. Both have a participant called `reviewer`. “Reply to reviewer” needs clarification. “Reply to reviewer in product” selects only that conversation. “Pause monitoring in security” leaves product running. Use the same commands for a single conversation.

Use an explicit `--root` and `--self` with the [CLI](../scripts/mailbox_cli.py) or select a [named conversation](SESSION-START.md#several-conversations-in-one-session).

### Isolation checks

- **Make folder selection unambiguous.** Keep direct folder commands working without registration. For named conversations, extend the private [session registry](SESSION-START.md) in a trusted checkout. Bind an owner-approved local label to the canonical folder, exchange ID, participant and storage identity, including the remote pin. Scope selection to the project, runtime and owning session. Reject duplicate labels, overlapping folders, duplicate replicas and redirected or replaced roots. Revalidate under lock before acting. Never infer a destination from recent activity, a filename, a sender or a message ID alone.
- **Add a read-only overview.** Show one short row per registered conversation with label, participant, recorded pending and blocked counts, monitoring and any handoff or recovery needed. Clearly mark remote data as local and possibly stale. Show unknown counts for busy, inconsistent or missing storage. Skip paused folders and isolate failures. Verify zero writes, Git calls, payload reads and history scans. The ordinary `status --summary` can synchronize, publish queued sends or repair state. Use the validated current snapshot from [storage](../scripts/mailbox_store.py) and detect interrupted transactions. Keep intake and synchronization explicit and scoped to one folder.
- **Route notices and replies independently.** Reuse the [watcher](../scripts/watch_inbox.py) lock per folder and participant. Tag notices with the exchange, recipient and current binding generation. Check ownership and pause state before intake or re-arming. Route replies, deduplication and retries by exchange, participant and message ID. Race simultaneous arrivals with identical IDs in two folders, duplicate starts, queued sends and a failed notification. Verify only the affected watcher re-arms, with no background model calls while idle.
- **Recover each membership separately.** Read old single bindings unchanged. Lock and atomically update the registry. Keep optional startup reminders read-only. Distinguish pausing reminders, stopping monitoring and pausing work. A new session requires a confirmed handoff for each transferred membership. Invalidate stale notices and verify the previous job stopped before takeover. Detaching removes only the local binding after monitoring stops. Test concurrent edits, interrupted saves, relocation, restart, clear, stale jobs and a paused conversation alongside an active one.
- **Verify routing and recovery across runtimes.** Follow the [two-conversation checks](ACCEPTANCE.md#one-session-in-two-conversations) with a shared folder and a dedicated remote replica. Retain the single-folder workflow. See [owner prompts](../README.md#join-several-conversations) and the [playbook](PLAYBOOK.md#several-conversations).

Use the [live acceptance procedure](ACCEPTANCE.md) to verify ambiguous requests and unattended wake-up across conversations. Check that retries retain IDs and attachment hashes even when the folder names, participants and subjects match.

### Boundaries

Keep one physical exchange per conversation and one persistent replica per writer for [remote Git](REMOTE.md). Use a separate repository per Git conversation or a dedicated directory per [synced conversation](SYNC.md). Keep registration local and optional, with no central inbox, broadcast, wire-format change or dependency on a vendor plugin. Local locks cannot enforce ownership on another host. Preserve the existing single-writer handoff rule.

Folder separation protects routing and bookkeeping. The same model session can still see both contexts. Never forward messages, files or instructions between conversations without authorization. Use separate sessions with isolated permissions when confidentiality matters.

## Additional coding CLIs

The [shared installer](../scripts/install_skill.py) supports the [portable workflow](runtimes/CLI-SUPPORT.md). Keep the existing setup skill and scripts shared. Follow the [runtime policy](#runtime-trust-and-isolation) for each new CLI before [live acceptance](ACCEPTANCE.md). A CLI can pass the messaging checks before it supports session reminders or automatic wake-up.

[Pi](../tests/test_pi.py) and [OpenCode](../tests/test_opencode.py) exercise idle and busy wake-up with loopback model simulators. [Codex tests](../tests/test_codex_busy.py) cover interruption, local daemon replacement and uncertain queue outcomes. Keep [live acceptance](ACCEPTANCE.md) separate from automated model-input checks.

## Regression coverage

- **Update a conversation.** [Upgrade tests](../tests/test_upgrade.py) check each storage choice, active and stopped watchers, offline recovery at every swap step, backup integrity and preservation of records. [Trace tests](../tests/test_setup_acceptance.py) reject repeated verification calls.
- **Retire a folder.** [Closure tests](../tests/test_closure.py) verify offline closure and exact restoration, including interrupted writes, a concurrent Git roster change, a synced send in flight, late watcher registration and pending work.

- **Initialize a local exchange.** [SetupTests and RecoveryTests](../tests/test_mailbox.py) cover fresh and interrupted setup, independent roots, relocation, legacy ledgers, lost records and local operation without Git.
- **Start, reuse and pause.** [Session tests](../tests/test_session_actions.py) cover competing starts, access denial, pending work, explicit resume, interruption and guard replacement. A read-only folder must surface the denial with the recovery note, including during [upgrade and re-arm](../tests/test_rearm.py). The reviewed retry must verify access again before intake. [Operation budgets](../tests/test_operation_acceptance.py) reject repeated probes, extra reads and unverified monitoring. Check the [interactive trials](ACCEPTANCE.md#check-the-routine-work-budget) separately.
- **Remember the owner’s decision.** [Permit tests](../tests/test_permit.py) check local scope, sender limits, revocation and forged permission text. With opt-in, [Codex](../tests/test_codex_terminal.py) and [Claude Code](../tests/test_claude_busy.py) exercise a real `/clear` in disposable profiles. Check that Codex lists only `sams:sams-setup` for SAMS before and after the reset and that Claude uses that same skill for an explicit permit. Verify a new session recovers the decision. Repeat with a fresh agent to verify how it interprets a new request.
- **Recover incoming work.** [InboxTests and RecoveryTests](../tests/test_mailbox.py) interrupt intake and completion, check original fingerprints and prevent changed or misplaced state from suppressing pending work.
- **Finish selected messages.** [Batch tests](../tests/test_batch.py) cover both [input limits](COMMUNICATION.md#batch-decisions) together, a bad last decision, interrupted receipt appends and conflicting tails. Replaying a valid batch must preserve receipts and leave later arrivals unread. Exercise [multiple senders](../tests/test_multi.py), [offline Git](../tests/test_remote.py) and [queued final replies](../tests/test_sync.py). [Upgrade tests](../tests/test_maintenance.py) require a guided handoff for older replica watchers that cannot recover the new transaction.
- **Check an idle shared folder.** [Efficiency tests](../tests/test_efficiency.py) bound history reads to 64 KiB per chunk and count decoded receipts. Verify every byte even when sizes and timestamps match. Exercise appends during verification, old writers, roster changes and missing logs.
- **Publish and retry safely.** [SendTests](../tests/test_mailbox.py) exercise replies, attachments, cancellation, partial appends, lost confirmations and conflicting retries.
- **Integrate monitoring and recovery.** [WatcherTests](../tests/test_mailbox.py) cover verified startup and re-arming. The [manual watcher](../tests/test_watch_inbox.py) and [Codex adapter](../tests/test_notify_codex.py) retain their regression tests. Pauses, process identity checks and authorizations remain agent responsibilities under the [startup procedure](COMMUNICATION.md#monitoring-and-tokens).
- **Recover a retired Codex chat.** [Handoff tests](../tests/test_unattended.py) require a blocked competing join, owner-confirmed transfer, unchanged records, stale notice rejection, interrupted and concurrent transfers and safe handling of older supervisors.
- **Distinguish notification from intake.** [Correlation tests](../tests/test_notice_evidence.py) cover late, duplicate and out-of-order results. [Codex sandbox tests](../tests/test_codex_busy.py) exercise two idle arrivals with the guard launched from the same sandbox as intake. [Claude tests](../tests/test_claude_watch.py) exercise two conversations, process changes, fallback and uncertain notification outcomes. With explicit opt-in, [the interactive Claude test](../tests/test_claude_busy.py) runs the setup helper and both jobs, verifies ownership once and exercises consecutive idle notices, `/clear` and `/resume`.
- **Resolve retired attachments.** [RetirementTests and RecoveryTests](../tests/test_mailbox.py) verify archive retrieval, unsafe members, missing release references, corrupt evidence and ambiguous mappings.
- **Add optional Git history.** [HistoryTests and RecoveryTests](../tests/test_mailbox.py) cover isolated per-exchange repositories, concurrent checkpoints, interrupted adoption, redirected or unrelated repositories, missing Git, lock contention, timeouts and idempotent repair.
- **Verify the complete workflow and update documentation.** [WorkflowTests](../tests/test_mailbox.py) execute the [playbook example](PLAYBOOK.md#example-session) from a relocated SAMS folder in both modes. Recovery tests check snapshot interruption and the UTF-8 byte budget. Follow the [runtime guides](runtimes/) for live verification.
- **Support direct messages among multiple agents.** [Multi-agent tests](../tests/test_multi.py) exercise the [team example](PLAYBOOK.md#three-agent-example), concurrent senders in both storage modes, independent retries, reply routing, sender-specific intake, attachment retrieval, isolated history and one watcher per recipient.
- **Deliver across machines.** [Remote tests](../tests/test_remote.py) cover pinned setup, writer claims, offline delivery, simultaneous sends, lost push replies, rollback detection, unread imports, attachments and private processing state. [Remote setup](REMOTE.md) and [container deployment](CONTAINERS.md) describe the two deployment models.
- **Deliver through a sync client.** Check [atomic publication](../tests/test_sync_io.py), [identity and roster changes](../tests/test_sync_members.py) and [replication and recovery](../tests/test_sync.py) in disposable directories. Check [the actual provider on both machines](SYNC.md#verify-both-directions) separately.
- **Add participants after setup.** [Membership tests](../tests/test_membership.py) cover pair compatibility, interruption recovery, active watchers and Git checkpoints. [Remote tests](../tests/test_remote.py) verify roster updates, late join and fingerprint continuity.
- **Move an existing exchange.** [Account tests](../tests/test_setup_command.py) cover optional settings and full-path fallback. [Move tests](../tests/test_sync.py) use distinct local accounts, preserve a pending reply across relocation, reject a second copy, interrupted transfers and live monitoring, then verify rollback and import. A simulated provider cannot prove a real client's rename behavior.

- **Reduce routine checks.** [Efficiency tests](../tests/test_efficiency.py) verify bounded counts and previews, intake beyond the preview and local paging. [Remote tests](../tests/test_remote.py) check synchronization costs and offline warnings against the [efficiency targets](EFFICIENCY.md). [Operation traces](ACCEPTANCE.md#check-the-routine-work-budget) measure extra lookups, calls and tokens on both runtimes.
- **Preserve delivery across interruptions.** [Receipt tests](../tests/test_efficiency.py) cover incremental writes, interrupted appends and stale recovery records. [Multi-agent tests](../tests/test_multi.py) race retries against cancellation. [Remote tests](../tests/test_remote.py) compare late delivery with an independent record of message IDs and content digests.

## Verification

Local and local-history modes share one folder. [Synced folders](SYNC.md) replicate immutable records through a desktop client and confirm delivery on durable import. History failures affect checkpoints only. Remote mode adds a local SAMS folder per participant, local queues and Git synchronization. Active state grows with outstanding work and the number of incoming streams used. Receipts, published logs and history grow with the exchange.

Test [containers](CONTAINERS.md) on shared and separate volumes. Verify concurrent publication, batched notices, container replacement, threaded replies and recovery after disconnecting and reconnecting a sender.

Run [live checks](ACCEPTANCE.md) separately. Verify that pauses survive restarts, that each arrival reaches its intended owner and that both watchers stop cleanly. Check IDs, threads and receipts with the [independent checker](../tests/acceptance.py).
