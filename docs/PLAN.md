# SAMS implementation plan

**Completed 2026-12-14.** The [protocol](COMMUNICATION.md) governs exchanges. The [playbook](PLAYBOOK.md) covers setup, monitoring and recovery. The [full suite](../CLAUDE.md#verification) passed 91 tests on macOS with Python 3.15.2 and Git 2.54.0, including resumption after moving the protocol under `docs/`. The suite uses temporary roots and simulated notification targets.

## Work sequence

- [x] **1. Initialize a local exchange.** [SetupTests and RecoveryTests](../scripts/test_mailbox.py) cover fresh and interrupted setup, independent roots, relocation, legacy ledgers, lost records and local operation without Git.
- [x] **2. Recover incoming work.** [InboxTests and RecoveryTests](../scripts/test_mailbox.py) interrupt intake and completion, check original fingerprints and prevent changed or misplaced state from suppressing pending work.
- [x] **3. Publish and retry safely.** [SendTests](../scripts/test_mailbox.py) exercise replies, attachments, cancellation, partial appends, lost confirmations and conflicting retries.
- [x] **4. Integrate monitoring and recovery.** [WatcherTests](../scripts/test_mailbox.py) cover verified startup and re-arming. The [manual watcher](../scripts/test_watch_inbox.py) and [Codex adapter](../scripts/test_notify_codex.py) retain their regression tests. Pauses, process identity checks and authorizations remain agent responsibilities under the [startup procedure](COMMUNICATION.md#monitoring-and-tokens).
- [x] **5. Resolve retired attachments.** [RetirementTests and RecoveryTests](../scripts/test_mailbox.py) verify archive retrieval, unsafe members, missing release references, corrupt evidence and ambiguous mappings.
- [x] **6. Add optional Git history.** [HistoryTests and RecoveryTests](../scripts/test_mailbox.py) cover isolated per-exchange repositories, concurrent checkpoints, interrupted adoption, redirected or unrelated repositories, missing Git, lock contention, timeouts and idempotent repair.
- [x] **7. Verify the complete workflow and update documentation.** [WorkflowTests](../scripts/test_mailbox.py) execute the [README example](../README.md#example-session) from a relocated bundle in both modes. Recovery tests check snapshot interruption and the UTF-8 byte budget. The [runtime guides](runtimes/) distinguish earlier live evidence from the simulated SAMS checks.

## Verification

Mailbox outcomes use the same local files in both modes. Git failures affect history only. Active state grows with outstanding work. Receipts, published logs and history grow with the exchange.

| Phase | Acceptance checks |
|---|---|
| 1 | Setup and adoption (local setup), Lost state |
| 2 | Intake interruption, State growth, Restart integrity (intake), Reconciliation, Compatibility and isolation, Recovery output |
| 3 | Publication interruption, Cancellation, Attachment syntax |
| 4 | Restart integrity (watcher), Watcher lifecycle, Runtime delivery |
| 5 | Retirement |
| 6 | Setup and adoption (Git adoption), History isolation, History failure |
| 7 | Checkpoint, User workflow |

Live wake-up claims for the new commands require the [separate delivery check](COMMUNICATION.md#monitoring-and-tokens) in an authorized idle session. No live exchange was started during implementation.
