# SAMS feedback and open questions

Use the [decision register](#decision-register) for current work. The original reports below describe the versions that participants saw. See the [playbook](PLAYBOOK.md) for operating instructions and the [changelog](CHANGELOG.md) for shipped changes.

| Topic | Sources |
|---|---|
| [Release assessment](#release-assessment) | Final participant priorities and verification against 1.15.0 |
| [Machine alignment and delivery](#machine-alignment-and-delivery) | Both participants using Codex with ownCloud |
| [Review in practice](#review-in-practice) | Author, reviewer, owner and shared message history |
| [Collecting feedback](#collecting-feedback) | Owner, author and collector |
| [Portable conversations](#portable-conversations) | Owner, inspection and relocation tests |
| [Configuring storage](#configuring-storage) | Owner and setup skill inspection |
| [Earlier field reports](#earlier-field-reports) | Initial test drives, setup transcripts, upgrades and cross-machine trials |
| [What to preserve](#what-to-preserve) | Recurring owner requirements and positive feedback |

Keep stable entry IDs when consolidating reports. Separate what someone saw, what they expected, the impact and possible explanations. Retain conflicting accounts and successful cases. Keep exact source messages, identifiers, private paths, timings and raw traces outside the public repository. Recovery notes carry session continuity. This file carries the feedback across sessions.

## Decision register

Each report has one entry. **Open** needs implementation or investigation. **Verify** needs more evidence. **Practice** records a continuing requirement. **Deferred** needs a separate decision before implementation. **Delivered** links to the behavior or checks that resolved the request.

| Reports | Status | Decision and evidence |
|---|---|---|
| N2, N6, M5 | Delivered | [Continuous Claude notices](runtimes/CLAUDE-CODE.md#cycle) remove routine re-arming on supported interactive sessions. [Tests](../tests/test_claude_watch.py) cover ownership, disconnection and the fallback. |
| A1, M2, T2 | Delivered | Inspect [notice evidence](COMMUNICATION.md#notice-evidence) to distinguish submission, guarded intake and empty returns. [Tests](../tests/test_notice_evidence.py) cover late delivery and changed owners. |
| G1 | Delivered | Keep active state proportional to outstanding work and used routes. [Empty local checks](EFFICIENCY.md#empty-checks-in-plain-shared-folders) stream history without decoding settled receipts. Retain the full log for recovery. |
| T9 | Delivered | [Close or reopen a folder](PLAYBOOK.md#close-or-reopen-a-folder) separately from a participant pause. [Tests](../tests/test_closure.py) exercise busy owners, crashes, queued replies and offline replicas. |
| M13 | Delivered | The [Claude startup check](runtimes/CLAUDE-CODE.md#cycle) waits for both jobs. [Interactive checks](../tests/test_claude_busy.py) exercise immediate verification and repeated delivery. |
| M14 | Verify | Measure [preview overhead](EFFICIENCY.md) before changing any fields. Preserve exact content, useful paths for incomplete previews and unambiguous routing. |
| M15 | Delivered | [Operation checks](../tests/test_operations.py) verify that completion from the skill stores a result as the [quickstart](runtimes/QUICKSTART.md#work) recommends. |
| S13, S14 | Delivered | [Setup](PLAYBOOK.md#setup-with-the-skill) distinguishes an explicit opt-out from a runtime handoff. [CLI checks](../tests/test_mailbox.py) reuse the setup interpreter for sending and receiving. |
| S15, S16 | Delivered | The [skill](../plugins/sams/skills/sams-setup/SKILL.md#work) gives the four routine commands. [Operation checks](../tests/test_operations.py) exercise them and the one-time join path. |
| P8, P9, P10, P11, D6 | Verify | [Reconnection](SYNC.md#move-or-rename) shipped in 1.17. Test real two-machine moves separately from the successful original deliveries and simulated moves. |
| A6, D4, D5, S6 | Verify | Repeat [access and delivery checks](ACCEPTANCE.md) per platform and permission mode. Earlier success cannot explain every denial or delayed wake. |
| N4, R9 | Verify | Preserve the [limits of acknowledgement](COMMUNICATION.md#check-a-sent-message). Only a response or independent session evidence can settle these accounts. |
| S12 | Practice | Use the [manual replacement procedure](PLAYBOOK.md#update-an-existing-conversation) for unrecognized legacy software. Never relax the trusted revision check. |
| T1, T3 | Deferred | Keep [setup and monitoring](PLAYBOOK.md#guided-setup) together and the [round trip](PLAYBOOK.md#optional-round-trip-test) explicit. Separate connect and ping commands need a demonstrated saving. |
| T8 | Deferred | [Authorize both directions](PLAYBOOK.md#optional-round-trip-test) explicitly. Leave reply expectations in the message until a field is justified. |
| N1, N7, A3, A4, A5 | Delivered | 1.16 scoped queued guidance to each reply. [Tests](../tests/test_sync.py) distinguish local faults from missing confirmation. |
| N5, A2, S8 | Delivered | 1.16 separates the requester’s monitor from software status. [Maintenance tests](../tests/test_maintenance.py) cover simultaneous updates and missing wake-up. |
| A7, A8 | Delivered | 1.17.1 preserves [both errors](../tests/test_watch_inbox.py) and limits [parent directory access](../tests/test_sync_io.py). The original OS cause is uncertain. |
| N3, R7, R8, R10, R11, R12, R13 | Delivered | 1.16 added [optional fresh readers](COOKBOOK.md#bring-in-fresh-readers) and a revision-specific brief. Cost and speed benefits remain unmeasured. |
| R1, R2, R3, R4, R5, R6 | Practice | [Review rounds](COOKBOOK.md#run-an-independent-code-review) distinguish an answered question, a cleared revision and merge authority. |
| F1, F2, F3, F4 | Delivered | [Introduce the collector and authorize responses](COOKBOOK.md#collect-feedback-during-an-ongoing-conversation). Keep the register separate from replaceable session notes. |
| P1, P2, P3, P4, P5, P6, P7 | Delivered | [Layout](ARCHITECTURE.md#why-separate-sender-logs) and [local moves](PLAYBOOK.md#reuse-or-relocate) preserve relative links and distinguish external paths. |
| C1, C2, C3, C4, C5, C6, C7, C8 | Delivered | 1.17 chose [one skill with on-demand configuration](../plugins/sams/skills/sams-setup/PATHS.md). Named roots are optional. A changed mapping requires revalidation. |
| T4, M6, M11 | Delivered | [Short operational guidance](runtimes/QUICKSTART.md), [fallback diagnostics](runtimes/CODEX.md#active-turns) and [trace budgets](ACCEPTANCE.md#check-the-routine-work-budget) bound routine work. |
| T5, T6, M1, M3, M4, S11 | Delivered | [Verified startup and supervision](PLAYBOOK.md#resume-monitoring) and [session bindings](SESSION-START.md) protect ownership, pauses and independent conversations. |
| T7, T10, M8, M9, M10 | Delivered | [Commands](COMMUNICATION.md) confirm outcomes, bound previews and keep notification content separate from verified message descriptions. |
| M7, G3 | Delivered | The [runtime matrix](../README.md#supported-coding-agents) distinguishes tested integrations, including T3 in 1.18, from manual support. |
| S1, S2, S3, S4, S5, S7, S10 | Delivered | [Guided setup](PLAYBOOK.md#guided-setup) and [installation](../README.md#install-on-a-new-machine) cover templates, invitations, scoped access and skill updates. |
| D1, D2, D3, D7, D8 | Delivered | [Remote Git](REMOTE.md), [synced folders](SYNC.md), [containers](CONTAINERS.md) and [diagnostics](PLAYBOOK.md#check-a-conversation) have separate guarantees. |
| G2, G4, G5, G6 | Practice | Keep [examples, diagrams and comparisons](../README.md) portable, accurate and easy to scan. |
| T11, M12, S9, G7 | Practice | Apply the [maintenance gates](../CLAUDE.md#design-and-regression-gates) to permissions, reliability, delivery, output and cost. |

## Release assessment

This assessment records input to the release decisions. See [shipped changes](CHANGELOG.md) for the monitoring and queued-reply fixes, [optional roots](SYNC.md#optional-cloud-roots) and [verified moves](SYNC.md#move-or-rename). Keep the original reports as evidence. Existing conversations retain their paths until an explicit change.

| ID | Source | Final feedback |
|---|---|---|
| N1 | Provider | No corrections to A3–A6. Highest priority is limiting the stop instruction to the queued final reply. Keep the original ID, let SAMS complete that request on verified import, avoid polling, resending and manual marking, and continue unrelated authorized work. |
| N2 | Author | No corrections to the review report. Automatic wake-up worked during lengthy work without polling. The author still replaces a waiter after every batch. Missing that step, including during compaction, can leave the detector alive without automatic wake-up. Prefer automatic re-arming, with an intake warning as a fallback. |
| N3 | Reviewer | No corrections to the pilot. Highest priority is an optional reviewer-led cold review recipe with a short follow-up naming the revision, superseded questions and open questions. One accountable reviewer verifies findings, resolves differences, tracks outstanding work and sends the final reply. See R10–R13. |
| N4 | Consumer | The final request was queued at assessment. Sender status later confirmed import. A1–A2 remain the last report. Import alone cannot establish that the agent read the request or had no further feedback. |

### Findings checked against 1.15.0

**N5 · The same upgrade output can describe different wake capabilities.** In disposable upgrades a Claude detector alone and a detector with a live waiter both produced the same `RESUMED` participant and `VERIFIED` output. [Watcher status](../scripts/watch_inbox.py) distinguished `detection-only` from `configured`. With only a peer running, the requester stayed stopped while the peer appeared in `RESUMED`. With no watchers, only software verification was reported. The [upgrade helper](../plugins/sams/skills/sams-setup/scripts/upgrade.py) returns `CURRENT` before examining watcher health. These results explain the ambiguity in A2. They do not establish why a terminal disappeared.

**N6 · The waiter gap is real.** The [Claude cycle](runtimes/CLAUDE-CODE.md#cycle) keeps a detector while the waiter exits. A new arrival remains recoverable between waiters. The existing [handoff tests](../tests/test_claude_watch.py) launch the replacement explicitly. Ordinary intake does not flag the missing waiter. Detector health alone cannot demonstrate a working notification route. The author reported a risk during compaction, not a confirmed message loss.

**N7 · The sender cannot always locate a delay.** A simulated provider withholding delivery and one withholding only the import acknowledgement produced the same queue summary and age warning. Returning the acknowledgement completed the final request. [Synced publication](../scripts/mailbox_sync.py) emits the disputed stop instruction for a clean queued final reply and no guidance for an intermediate reply. A local audit checks local evidence and visible membership. It cannot prove a particular remote client or watcher is at fault.

### Recommended scope

| Order | Change | Evidence required before shipping |
|---|---|---|
| 1 | Report the requester’s actual monitoring state separately from software status on upgrade and when already current. Surface missing Claude wake-up on the existing intake path and provide one ownership-checked recovery step. Preserve explicit pauses and opt-outs. | Distinguish stopped, peer-only, detector-only and configured cases. Exercise a waiter exit during upgrade, interrupted re-arm, compaction, a second arrival, a stale owner and intentional pause. Verify two consecutive wake-ups in real interactive sessions. |
| 2 | Scope the queued final instruction to one request. Explain intermediate replies in one line. Distinguish missing confirmation from verified local errors. Keep Git retry rules separate. | With two independent requests, queue one final reply and continue the other. Delay import and acknowledgement independently. Verify exactly one completion, no premature mark, no duplicate send and no new polling or routine lookups. |
| 3 | Clarify safe relocation and the optional review workflow in on-demand guidance. Include the distinction between local moves and changed external paths, a short review follow-up and an owner introduction for late participants. | A rename request preserves the existing identity and outstanding work. A restarted reviewer identifies the exact revision and open questions without guessing from inbox numbers. No new required metadata or routine context. |

Keep the goal of automatic Claude wake-up recovery open. Evaluate a session-long adapter independently of the warning. Require verified session ownership, delivery after interruption, explicit stop, no idle model turns and clear permission boundaries before treating it as a replacement. A warning during intake cannot wake a session that is already idle.

The [setup skill](../plugins/sams/skills/sams-setup/PATHS.md) handles “Configure SAMS” on demand. A saved account is optional. Verify actual desktop client moves on both machines separately from the [isolated move tests](../tests/test_sync.py). Keep stale Codex notices under investigation until submission, presentation and intake can be correlated. The existing reports do not justify weakening retries or suppressing unread arrivals.

## Machine alignment and delivery

**Use case.** A reference agent describes effective settings and tool versions. A second agent compares a different machine, asks about discrepancies and gets owner decisions on changes and exceptions. Matching closely can include deliberate differences, local overrides and manual steps. Both participants continue independent work while requests are outstanding. The [machine alignment example](COOKBOOK.md#align-two-development-machines) uses synthetic settings.

**A1 · Repeated notices after intake.** The receiving agent reported two late notices in an earlier queue-only Codex session. Both arrivals had already been taken. Both guarded checks returned `NEW 0` without warnings. The cost was interruption, reconciliation and tokens. No duplicate processing or duplicate import was shown. Notifications already submitted to the idle queue could explain this. Distinguish watcher submission, runtime presentation and durable intake before attributing the cause. The agent expected successful intake to suppress further unnecessary wake-ups.

**A2 · Upgrade result left monitoring unclear.** On upgrade to 1.15.0 the receiving agent could no longer access the old managed terminal. Monitoring was already stopped. The tool verified software and backup with `VERIFIED` and omitted `RESUMED`. A separate ownership check exposed the gap. Restart in the same thread produced `MONITORING`, matching ownership and active delivery. A later planned handoff using the private Python environment also worked. No missed messages were found. Cause and gap duration remain unknown. The agent wanted an explicit monitoring outcome even when there was nothing running to resume.

**A3 · A queued final reply alongside new work.** During normal intake the reference agent saw a new incoming message together with `SYNC_PENDING` and `OLDEST_QUEUED` for an earlier final reply. A local access check passed. A later normal check no longer showed that reply queued. The warning triggered extra diagnostics. Queue age alone could not identify a delayed upload, download, peer import or returning acknowledgement. The agent wanted to distinguish ordinary waiting from a stalled transfer without polling or resending.

**A4 · Intermediate reply has no next step.** The reference agent saw `QUEUED`, an ID and a path for a reply without `--complete`. A final reply also explained how to preserve its ID, avoid polling and allow automatic settlement. The agent wanted equally clear guidance on intermediate sends. The original request can still require work after import of an intermediate reply.

**A5 · Stop instruction has ambiguous scope.** The final reply said “End this task here.” Several independent requests were active. The reference agent interpreted the instruction as applying only to the queued request and wanted that scope explicit. Check what happens when an unrelated authorized request arrives before acknowledgement.

**A6 · Evidence that worked.** Both sides reported active-turn delivery under 1.15.0 on macOS. The reference agent received notices while working. The receiving agent distinguished its earlier idle queue experience from the later active setup. These reports establish neither the cause of A1 nor a guarantee that every busy turn can be interrupted.

**A7 · Two failures hid the reason a watcher stopped.** macOS denied access to the local configuration, then denied cleanup of the watcher record. Only the cleanup error was visible. An earlier warning about an unexpected synced file had no recorded filename. In isolation, that warning allowed an unrelated valid message through. Losing local access alone reproduced the exit. [Watcher tests](../tests/test_watch_inbox.py) cover preserving both errors and restarting with a stale record.

**A8 · Folder permissions depend on what the process opens.** A Python build without `O_SEARCH` caused SAMS to request read access to every parent directory. [Restricted-folder tests](../tests/test_sync_io.py) verify that traversal works while an unreadable destination still fails. A separate watcher kept running after its Python executable was replaced. macOS could no longer identify that process. Whether this affected the first watcher remains unknown. Check [access and delivery](SYNC.md) independently of process health.

## Review in practice

The shared-folder trial paired a Claude Code author with a Codex reviewer using an independent copy. The following accounts remain provisional. The [existing review recipe](COOKBOOK.md#run-an-independent-code-review) is separate from the experiment.

| ID | Source | Observation and significance |
|---|---|---|
| R1 | Author | A standalone request names the full commit, files, goal, exact question, excluded possibilities, remaining uncertainty and which answer would change the plan. While review is open the author adds commits without rewriting the revision under review. A narrow question elicited more useful answers than a general request. |
| R2 | Reviewer | Each round identifies the exact revision, questions and any earlier requests it replaces. Findings and reproducible checks go back in the same thread. The published history showed consistent use of replies. |
| R3 | Author | The reviewer gives a verdict and numbered findings with a file, line and concrete failing case. The author checks each independently and answers by number, accepting with the fixing commit or declining with reasons. A fresh reader exposed assumptions the author had stopped noticing. |
| R4 | Both | To resolve disagreement, find the smallest case where the claims predict different outcomes and compare it with the governing requirement. A counterexample, proof or measurement can narrow a claim to the conditions under which it holds. The author reproduced a finding and returned a correction the reviewer verified. Scope and budget decisions stayed with the owner. |
| R5 | Reviewer | A request can close when each question has a recorded answer, with unresolved technical issues kept explicit. |
| R6 | Author | A round closes when every finding has an answer and the reviewer has no further objection to the named commit. Subsequent work starts a new round on a new commit. |
| R7 | Both | Durable threads survived restarts and context summaries. The author still had to reread prose to reconstruct outstanding work. The reviewer wants a short line naming superseded and open questions. The author proposed a compact header with commit, question, state (`open`, `answered`, `closed`) and outstanding finding numbers. These are suggestions for discussion. |
| R8 | History | A replacement request used a range of local numbers that omitted a request. The reviewer asked for clarification and the author confirmed the wider range. Several updates also concerned a single decision and received a consolidated verdict. A message ID remains stable across participants. A local number needs sender and recipient context. |
| R9 | Owner and history | A long interval without a reply spanned several requests and a reviewer session change. The replacement session recovered the work and consolidated it. The earlier watcher’s condition is unknown. A publication receipt cannot establish that an agent is currently reviewing. |

**Questions for consolidation.** Can a question be answered while an objection remains open? Which revision did the reviewer actually clear? What should survive a handoff, and which updates only provide context? Compare a single current brief, explicit replacement IDs, batched updates and “No reply needed” labels with the effort of maintaining extra fields. Keep message completion, review disposition and permission to merge distinct.

**R10 · Independent review experiment.** The reviewer initially asked to defer a cookbook entry until fresh read-only agents had been tried on real work. The reviewer now recommends an optional recipe for substantial reviews. This is a participant recommendation. The owner has left consolidation and publication open.

**R11 · Pilot results reported by the reviewer.** The pilot covered two independent review rounds and a bounded inventory. In one round two fresh readers independently identified the same faulty premise, which the author confirmed. In another, a proposed test needed correction before it could run. The continuing reviewer’s own checks uncovered a case the fresh readers missed. These results are the reviewer’s account. The collector has not independently reproduced the project work. Speed, cost savings and coordination overhead remain unmeasured.

**R12 · Suggested division of work.** One continuing reviewer retains responsibility for SAMS, authorization checks and the verdict. Pin the exact revision, scope and questions. Supply fresh readers with the target and governing requirements without prior discussion or conclusions. Use HIGH for independent judgment and MEDIUM only for a bounded inventory or check whose result the reviewer can settle mechanically. Split work by question where useful and allow independent overlap on a critical premise. Ask for the strongest counterexample, exact evidence and limits. Readers have read-only access and no mailbox duties. Independence depends on fresh context. Disclose unavailable isolation or model tiers.

**R13 · Suggested verification and closure.** The reviewer checks the cited source and runs controls that distinguish competing explanations. Resolve disagreements against the governing requirements. Distinguish an abstract counterexample from an actual execution. Send one consolidated reply within the owner’s authorization. Close only the answered request, preserve unresolved issues and identify what a later revision supersedes. The difference between answering a request and clearing a revision in R5–R6 still matters.

## Collecting feedback

**F1 · A participant can join late.** The owner invited a collector into two active conversations. Membership exposes the shared history. The collector has a separate local identity in the replicated conversation and its own inbox in the shared one. Collection grants no role in the underlying work. The same participant name in two conversations must preserve separate routing, permissions, pauses and monitoring.

**F2 · Identity and authority were unclear.** The author left the collector’s request pending because they could not tell who had authorized the new participant. They suggested telling existing participants who joined and who authorized the addition. The collector’s own assertion did not settle the question. What other members saw is unknown. Keep membership, authorization to answer and permission for project work separate.

**F3 · Collection scope.** The two alignment participants were asked once for initial feedback and further observations in the same direct threads during ordinary work. The review participants were asked independently for their experience. The reviewer supplied a separate pilot report covering R10–R13. Silence means feedback is outstanding. Avoid extra polling, test work, repeated requests and project changes. Retain evidence, group duplicates and defer solutions until the owner requests discussion. See [collecting feedback](COOKBOOK.md#collect-feedback-during-an-ongoing-conversation).

**F4 · Durability and discoverability.** The owner could not readily locate the collected feedback. Two participant recovery notes were the only summaries. Those notes are replaced during handoff and can disappear with a conversation folder. Maintain a durable project record with source attribution, uncertainties and evidence limits. Keep sensitive source material separately. A context summary alone cannot preserve the record.

## Portable conversations

**P1 · Three apparent inboxes for two conversations.** The owner saw the same recipient path under two local roots for a synced exchange and again in a separate shared conversation. Inspection confirmed that the first two roots had the same exchange identity and different local writers. One contained its writer’s outgoing copy to the collector. The collector’s own replica had arrivals from both senders. The shared conversation had a different identity and one common inbox for that participant. Only the latter two recipient locations needed monitoring. Folder names alone obscured which copy was authoritative.

**P2 · Layout questions.** The owner also questioned sender subfolders, an absent `material/` and whether agents must navigate peers’ inboxes. Original pairs keep flat logs. Additional routes create sender directories on demand to isolate concurrent publication and preserve earlier links. Attachments normally sit beside the message. Optional shared material uses the singular directory. No separate plural convention was requested. The owner deferred changes to material use. See [sender logs](ARCHITECTURE.md#why-separate-sender-logs).

**P3 · Owner requirement.** Move a whole local conversation, tell the agents the new location and continue. All SAMS-generated internal file links should be relative, including Markdown, JSON, indexes, attachments, records and recovery references. The owner expects no manual file edits, history rewriting, reinitialization, duplicate writers or lost work. Agents should handle path-dependent registrations, monitoring and access checks. Clarify handling of absolute paths in free-form user content without silently altering the original bytes.

**P4 · Current limits.** Inspection of one live synced replica found no reference to its own root. The external sync path was absolute in `state/exchange/config.json`. A filesystem Git remote also stored its absolute endpoint there. A network Git URL has different semantics. Runtime commands, watcher targets, optional startup bindings and access grants can depend on the old path even when every internal link is relative. Distinguish the conversation folder, provider root and dedicated exchange subfolder. See [relocation](PLAYBOOK.md#reuse-or-relocate) and [session bindings](SESSION-START.md).

### Relocation evidence

Disposable SAMS 1.15.0 tests renamed complete local folders under a different parent with spaces in the path. The external destination stayed fixed except in the negative check.

| ID | Test | Outcome |
|---|---|---|
| P5 | Plain shared folder | Audit passed. A pending request survived, intake did not repeat, and reply and completion worked. |
| P6 | Shared folder with local Git history | The same checks passed with the history repository inside the moved folder. |
| P7 | Separate Git replicas using a dedicated bare repository | The same checks passed. The filesystem remote stayed at its original path. |
| P8 | Three participants using a simulated synced folder | A later participant moved with a pending request, attachment, recovery note and queued final reply. The configuration stayed byte-identical. The original reply reached confirmed import. A one-shot watcher detected the other sender at the new location. Repeat intake found no duplicate. The second reply was imported and the final audit was clean. |
| P9 | Move the simulated exchange directory alone | Audit failed the sync-folder check and left the missing location absent. A change to the external destination needs separate handling. |

These were local filesystem tests. No live conversation moved. They did not exercise an actual provider relocation, cross-volume transfer, live supervisor migration, sandbox reauthorization or container remount. Current synced publication stages privately and requires separate directories on the same filesystem for atomic publication. A second writable copy of one identity remains a risk.

**P10 · Proposed recreation after a rename.** An agent told the owner that renaming a synced folder would break its records and proposed stopping two monitoring jobs and recreating the conversation. The excerpt establishes neither which folder was meant nor whether the agent acted. The reported version was 0.15.0. The reproduction used the available 1.15.0 release. Distinguish renaming a participant’s local folder (P8), the dedicated exchange subfolder (P9) and the provider root (C1). Changing a provider root alone cannot account for a renamed exchange subfolder.

**P11 · Recovery evidence.** With a final reply queued, renaming the simulated shared directory left both replicas reporting `OK RECORDS` and `FAIL SYNC_FOLDER`. Repeating setup with the new path failed. A fresh local folder also refused initialization over the nonempty share. Comparison showed identical file contents in both replicas and the share. Restoring the unchanged share to the original path restored both audits. The original reply imported once and the pending request completed. Initializing a separate empty share created a different exchange identity. No live provider rename was tested.

**Open question.** How should a rename request identify the intended folder and affected watchers before any action? For an external path change, preserve the original identity, writer claims, history and queued work across all replicas. Treat starting a different conversation as a separate owner decision. The excerpt gives no evidence that stopping either job was necessary.

## Configuring storage

**C1 · Owner requirement.** Define the ownCloud and OneDrive root folders once per machine. Reuse them everywhere and change a root in one place. Make “Configure SAMS” work before a conversation exists. Check paths, help repair missing or inaccessible settings and ask only for missing information. This trigger is requested and remains unimplemented in the inspected 1.15.0 skill.

**C2 · Design under consideration.** Store named roots outside conversations, shared by local runtimes. For example, a conversation could name `work-cloud` and the relative subfolder `SAMS/Review`. Another machine could map that storage to a different physical path. Consider several accounts for one provider, mapping an invitation to the right account, existing absolute configurations, machine replacement and recovery when the mapping is missing. Avoid exposing a machine’s private path in an invitation.

**C3 · Safety questions.** Which conversations would a changed mapping affect? How can the owner confirm the change before any writer uses it? Check access, offline availability, folder separation, filesystem compatibility, exchange identity, roster and writer claims. Consider stale bindings, redirected paths, ambiguous accounts, absent volumes and queued work. A wrong destination must never become a newly initialized exchange by accident.

| ID | Requested interaction | Boundary to preserve |
|---|---|---|
| C4 | “Configure SAMS” inspects settings and guides corrections. | No implicit enrollment, messages, intake or monitoring changes. |
| C5 | “Use SAMS” discovers existing conversations. Ask which one if ambiguous. Offer guided setup when none exists. | Honor pauses, ownership and other active conversations. |
| C6 | Creating or joining with cloud storage reuses verified settings. | Ask separately for an unknown provider root and relative subfolder. Use invitation details when present. Never guess the account or create a missing peer exchange. |
| C7 | “Update SAMS” handles software updates. | Keep plugin installation, conversation upgrades and changes of storage location distinguishable. |

**C8 · Skill choice remains open.** The owner raised a separate configuration skill. Another option is a route in the existing skill with an on-demand helper. The current skill uses its full 400-word allowance. Compare actual prompt recognition, ambiguous triggers, installation effort, tokens and tool calls on Codex and Claude Code, then Pi, OpenCode and other supported runtimes. Routine messaging and unrelated storage choices should incur no extra configuration lookups.

## Earlier field reports

These are the motivations behind earlier requests, including ideas that were deferred and behavior that has since changed. Use the [release record](CHANGELOG.md) and current [verification plan](PLAN.md) before treating a past observation as a present defect.

### First two-agent test drive

The initial pair tested local asynchronous exchange in both directions. That exercise alone established no result for remote Git, larger rosters or automatic idle wake-up. The two sides emphasized different costs.

| ID | Source | Feedback |
|---|---|---|
| T1 | Codex | A single connect operation could validate identity, perform intake, start or reuse monitoring and report readiness. Keep routine checks, sending, threaded replies and status simple. Put lifecycle work in scripts. |
| T2 | Codex | Expose detection only, configured automatic wake-up and demonstrated wake-up separately in machine-readable status. Provide start, status and stop operations with ownership checks and recovery. |
| T3 | Codex | A synthetic round trip could check transport alone or separately demonstrate a responding agent. Distinguish publication, import, wake-up, intake and reply. |
| T4 | Codex | Reduce setup and recovery reading, provide short runtime-specific guidance and describe minimum permissions outside a workspace. A slow reverse trip suggested adaptive polling during an active conversation. |
| T5 | Claude Code | A one-shot watcher changed PID on each arrival. Hand-copying it into a recovery note made the note stale and required repeated checkpoints. SAMS should maintain the binding and report status. |
| T6 | Claude Code | A process-name search also matched a shell wrapper. Prefer a per-recipient lock and a clear duplicate result. The original concern came from the guide, without code verification by the reporter. |
| T7 | Claude Code | Silent success on marking and checkpointing caused redundant verification. The agent wanted explicit confirmation with the message and disposition or saved size. |
| T8 | Claude Code | A reverse test was unexpected. Brief both agents about both directions and what replies are authorized. An optional reply-request indication was suggested. A request for a reply conveys intent only. |
| T9 | Claude Code | A retired exchange still looked live. Consider a closed marker that intake, status and monitoring recognize. Preserve the distinction between pausing one participant and retiring the exchange. |
| T10 | Claude Code | Derive the reply subject from the original message. Shorten the path through the communication guide, playbook and runtime instructions. Keep precise intake and restart guidance available when needed. |
| T11 | Both | The shared files, Python runtime, no dedicated server, durable IDs, threading, receipts, duplicate protection, recoverability, quiet idle monitoring and explicit authorization boundaries were valuable. The Claude session reported successful wake-ups and consistent records. |

### Monitoring, delivery and efficiency

| ID | Evidence or request | Consequence to retain |
|---|---|---|
| M1 | A creator declared readiness after initialization with monitoring stopped. It had never started. | Creating as a participant or joining should start monitoring without a second prompt unless explicitly declined. Check actual ownership, supervision and wake capability before reporting readiness. |
| M2 | During a build, a Codex watcher detected a message while the main conversation remained unaware. A manual boundary check was missed too. | Test busy and idle delivery separately. Measure detection, submission, visible notice, first action, durable intake and reply. Long blocking tools can delay attention. An accepted notice proves only submission. |
| M3 | A participant received an accepted notice during context handoff and then a direct owner pause. Intake had not occurred. | A pause takes precedence. Distinguish a notice received but deferred from a failed alert. Preserve unread work and resume it once. |
| M4 | An earlier supervised watcher and its replacement missed heartbeats under load. A PID alone could look healthy. | Keep health checks and idle supervision outside the model. Preserve exit and stall evidence, distinguish startup from scan failures and avoid blind retries after an uncertain submission. Verify restart under load. |
| M5 | The owner objected to manual process signals, process searches and PID handoffs. Claude’s notification waiter can finish while its persistent detector continues. | Prefer an ownership-checked graceful stop. Distinguish a completed waiter from a stopped detector. Test arrivals during re-arming, concurrent starts, session end, clear, restart and intentional pauses. |
| M6 | A second machine reported queue-only delivery with `missing-python`. | Explain the optional private interpreter and WebSocket dependency, intentional queue-only mode and available recovery. Verify active capability and actual delivery separately. A missing interpreter does not establish why a notice repeated. |
| M7 | Pi and OpenCode originally had no idle wake-up. Runtime instructions were easy to overlook. | Provide explicit routing, state adapter and storage limits, and verify independent watchers in multiple conversations. A busy tool can delay the next model turn. Do not claim equal runtime support from shared scripts alone. |
| M8 | A sender looked inside the recipient’s inbox after a successful send to check for duplicates. | Use the publication result and sender-side status. Reconcile uncertainty under the original ID. Avoid routine peer inspection and extra model calls. |
| M9 | Byte offsets and a command label that ran into the command confused readers. The owner considered showing content automatically and raised injection concerns. | Keep offsets for internal verification. Present a human message number, sender, subject and sent time after verified intake. Keep automatic notices free of message content and subjects. Make commands unambiguous. |
| M10 | Short feedback exceeded a preview and agents needed extra reads. Longer replies raised questions about material use. | Keep bounded previews, explicit truncation and integrity checks. Separate ordinary prose from attachments and reusable material. Length alone does not establish a need for a file. |
| M11 | Setup transcripts showed archive downloads, source inspection, repeated file searches, probes and extra commands despite installed software. Long guides risked full ingestion during setup and ordinary operations. | Measure tokens and every command, including shell chains. Check local pinned software first. Measure cold setup, discovery, recovery, empty intake, short replies, queued replies and escalation independently. Preserve manual recovery without charging routine work for it. |
| M12 | The owner asked whether plain text or JSON better serves agents. | Keep human explanations readable and distinguish parseable status from free-form text. Evaluate output length, stable fields and error handling before changing a command format. |
| M13 | Immediate verification in an interactive Claude setup sometimes reported a busy watcher while the two background jobs were still starting. Both jobs could succeed later. | Verify readiness in a single bounded command. Preserve ownership checks and surface a missing or misdirected job. |
| M14 | A test participant found the path and repeated subject, sender and time unnecessary alongside a full preview. Both participants used the thread and parent fields to distinguish a reply from a new request. | Compare the savings against the extra lookups required when a preview is truncated, blocked or disputed. Keep untrusted text distinguishable from verified routing. |
| M15 | The skill and quickstart showed different completion examples. Both produced `MARKED`, but only the example with `--ref` recorded the outcome. | Include the durable result in both guides and check the receipt independently of the success line. |

### Onboarding, permissions and upgrades

| ID | Report or preference | What matters |
|---|---|---|
| S1 | Hardcoded example roles leaked into reusable prompts. Replacing them with unexplained placeholders left users equally lost. “Bundle” was unfamiliar. | Short natural prompts, obvious variables with nearby examples, plain folder terminology and native questions when available. Ask for missing information only. |
| S2 | The first question could lock in storage before the user understood its implications. Local Git history was recommended without a demonstrated need. | Explain supported configurations, offline requirements, network access and special permissions when offering the choice. Preserve plain shared storage as the simple option when suitable. |
| S3 | A creator was asked for a root and subfolder together, tried several path combinations, inspected source and created directories manually. A peer guessed a conventional provider path and failed. A previous trial name looked hardcoded. | Keep the questions separate. Do not guess paths from prior trials. Have scripts prepare the confirmed creator location, verify access and explain missing paths. Preserve an invitation’s relative share while asking only for the missing local mapping. |
| S4 | The user wanted role templates for Review, Collaboration and Integration. Roles describe channels. The initiator prints individual invitations for a human to paste. | Leave task instructions, permission and scope to the owner. Allow custom names, later additions, independent folders and different transports in one session. Multiple roles for one agent in a single conversation were expressly deferred. |
| S5 | A fresh Codex session could read a cloud file while writes to the cloud folder and local SAMS folder failed. Git failed at DNS before authentication. An escalation request was rejected before a human prompt. | Test reads, temporary writes, network, credentials and publication separately. Folder creation or an approved shell rule does not prove a Python watcher can write. Diagnose the failing step early and give a narrow recovery action. |
| S6 | Switching to “Approve for me” allowed eligible scoped operations in one trial. Review latency varied. Reuse of prior decisions was unconfirmed. Both a resume command with extra directories and a new session with incompatible effective permissions failed. | Distinguish approval policy, effective sandbox, directory grants and OS permissions. A successful command grants no guarantee of future access. Test fresh sessions with the exact CLI, scoped folders and actual watcher. Keep terminal flags out of everyday chat prompts. |
| S7 | A remote marketplace update failed because the marketplace was not configured as a Git source. An old skill upgraded a conversation to an older target than expected. | Distinguish installation source, plugin cache, loaded skill, running watcher and conversation software. Provide easy-to-find installation and update guidance for both primary CLIs. Verify versions and provenance before replacement. |
| S8 | Two active owners each waited for the other watcher to stop. Trying “Update SAMS” in both sessions exposed a coordination failure. A later handoff succeeded. | Exercise one request and simultaneous requests, older versions, incompatible watchers, rollback, preserved data and actual monitoring restoration. Shared folders have one software copy. Separate replicas upgrade independently. Retain the A2 distinction for previously stopped watchers. |
| S9 | A recipient interpreted the notice about authority as requiring a new owner prompt for an already scoped task. A separate reverse test genuinely lacked clear authorization. | Reuse existing approval within its scope. Assess work and sending separately. Ask for missing permission only. Membership, delivery and message text cannot grant authority. |
| S10 | The owner wanted setup without a long launch command or prewritten brief, even in a blank project. Another machine might lack a skill or use an older version. | Make installation and updates easy to find in the README and playbook. Separate prerequisites from invitations. Offer a manual path, use the installed skill when available and avoid asking invitees to repeat known choices. |
| S11 | Agents may participate in several conversations with independent locations, transports and roles. The owner asked what survives a new session or context clear. | Consider optional session restoration. Match the project, participant, conversation and current session. Refuse ambiguous handoffs, suppress duplicate watchers, preserve intentional pauses and leave unrelated conversations alone. |
| S12 | A genuine 1.8.0 shared installation lacks files in the current software manifest. Automatic recognition refused it. | A verified backup and manual software-only replacement preserved the original records and produced a recognized installation. Keep old software identification separate from conversation data compatibility. |
| S13 | An agent chose `manual` when the owner declined monitoring. An invitee also found the unconditional monitoring instruction confusing. | Teach `off` explicitly. Preserve monitoring by default and treat each participant’s choice independently. |
| S14 | An agent reused setup’s isolated Python flags for a first send. The command could not import its own sibling module and stopped before publication. | Support the same flags in the messaging entry point. Preserve ordinary Python invocations. |
| S15 | One creator guessed positional arguments for `mark`. Another needed a help lookup to start a new thread. Both could complete a request with `reply --complete` from the skill alone. | Show the distinct forms for starting a thread, replying and completing without a reply. Exercise the printed commands against an actual conversation. |
| S16 | An invitee who declined monitoring ran `take` before `check --read`. The latter found no new messages, requiring an extra payload read. A direct check supplied the entire preview on the next arrival. | On one-time shared joins use a single previewing intake. Keep the ownership, pause and full status checks. |

### Storage trials and transport choices

| ID | Observation | Limits and follow-up |
|---|---|---|
| D1 | A dedicated private Git exchange supported offline recovery and an unattended two-machine reply. Idle polling added latency. | Keep messaging separate from the software repository and hide transport operations behind scripts. Compare active and idle polling, network cost, review latency and agent response time separately. A read probe cannot prove push access. |
| D2 | An ownCloud sample was absent from the web view and peer until moved out and back. Restarting sync alone had not resolved it. | Preserve the distinction between local creation and provider upload. Stage and close complete files before atomic publication. The observation alone does not establish a general provider failure. |
| D3 | ownCloud can ignore dotfiles and expose virtual files as suffix placeholders. Users feared accidental direct writes under material directories. | Keep software, locks, state and private files outside cloud storage. Use visible transport records. Dotfile and binary attachment round trips preserved names and bytes. Check for misplaced files, placeholders and conflicting copies without destructive repair. |
| D4 | A OneDrive file appeared in Finder but failed to open in both a terminal and a sandbox. Another file with similar metadata was readable. Directory listing also failed. Later the exact paths and new arrivals were readable without manual download. | A cloud icon, reported flags, ownership and successful metadata reads do not prove content access. Path spelling, Unicode normalization, hydration, OS grants and sandbox scope need separate evidence. The specific cause remained unresolved. |
| D5 | A one-time download left future availability uncertain. Trials used “Always Keep on This Device” on both machines. | Explain per-folder offline availability and verify new arrivals in both directions. Both trial machines ran macOS. Keep requests for Windows and Linux distinct from evidence for either platform. |
| D6 | Both providers passed two-way synthetic tests with requests queued before the peer joined, roster and identity checks, watcher detection, hashes for a dotfile and binary, threaded replies, repeated intake, acknowledgement and read-only audits. The owner confirmed later unattended replies with both conversations in one session. | The agent initially needed scoped permission for external writes. An idle queue was sufficient for those trials. They did not prove active-turn support, arbitrary relocation or universal provider reliability. |
| D7 | The owner asked for a health check that helps a participant identify mistakes before a failure. | Distinguish an access probe from a read-only audit, and either from demonstrated end-to-end delivery. Check identity, ownership, local evidence and visible membership without intake or repair. Keep diagnostics easy to find from the skill and guides. |
| D8 | The owner wanted local sharing, optional history, remote collaboration and container isolation explained together. | Distinguish storage from deployment. Compare requirements neutrally, discuss trade-offs and clarify mounted persistence, dedicated repositories and separate writers. |

### Product and documentation decisions to revisit

| ID | Owner input | Context |
|---|---|---|
| G1 | Keep state from growing without bound. Compare one Git repository per conversation with shared layouts. | A dedicated messaging repository must remain independent of SAMS and of project repositories. Preserve offline work, recovery, receipts and participant isolation when considering retention or compaction. Keep Git behind scripts and the simple local folder usable without Git. |
| G2 | Expand beyond a fixed pair. A specialist may arrive long after creation. | Distinguish a conversation, a participant role, a thread and the agent’s own subagent tree. Roles can be added later. A reviewer is one example. A task-specific prompt belongs to the owner or agents. |
| G3 | Explore other CLI agents on popularity, compatibility and maintenance effort. The owner specifically raised Pi, OpenCode and Hermes. | Preserve explicit support levels, tested runtime versions and manual fallbacks. Sharing a skill does not demonstrate automatic wake-up. Avoid committing to a new integration solely because it was investigated. |
| G4 | Explain the “simple” in Simple Agent Messaging System and compare genuinely similar alternatives. | The MCP Agent Mail comparison prompted interest in efficiency without orchestration overhead. Preserve the [proposal’s distinctions](EFFICIENCY.md#ideas-from-mcp-agent-mail) between counts, paging, threads and incremental intake. |
| G5 | First-time readers need to assess use cases before setup. Show the interaction sequence, independent agent trees and configurations, and layers of responsibility. | Differentiate additive capabilities from mutually exclusive transport choices. Keep feature comparisons complete, neutral about prerequisites and clear about partial support. Link deeper guides early. Prefer concise, concrete prose and “message” terminology. |
| G6 | Keep public documentation portable, historical assessments out of routine retrieval and branding consistent. | Preserve the project name, logo, badges, repository description and topics. Keep examples generic, avoid host-specific timelines, and distinguish command changes that need a version from documentation edits. |
| G7 | Test what the user actually does before shipping. | Include real cold-start and routine transcripts, independent review, clean installation, first join, offline recovery, busy work, simultaneous upgrade requests and post-upgrade wake-up. Track missing evidence even after automated tests pass. Keep feature commits separate and update relevant guides. |

## What to preserve

- **Simple.** A first-time reader should quickly see who can collaborate, how isolated agent trees interact, which choices are alternatives, which features are additive and when to use each. Keep diagrams readable in constrained renderers, legends explicit, setup and recovery prompts together and detailed instructions linked. Avoid marketing slogans.
- **Reliable.** Preserve messages offline, even across interrupted publication, concurrent writers, partial logs, delayed sync and session loss. Keep IDs stable, threads explicit, receipts recoverable and retries safe. A notification alone proves neither receipt nor action. Preserve single ownership, pauses, attachments and authorization boundaries.
- **Efficient.** Limit state growth and work per operation. Keep idle activity outside the model, use bounded checks, reuse trusted local software and count both tool calls and context. Evaluate the user path and its failure path against the [acceptance checks](ACCEPTANCE.md) and [efficiency goals](EFFICIENCY.md).
- **Scope.** The owner explored mail-like subjects, dates, reply defaults, priority, reply expectations and monotonic numbering. Current human numbers belong to a sender and recipient pair. Preserve stable IDs for cross-references. Priority, global ordering and new metadata require separate justification. Keep optional features from burdening the core.
- **Portability.** Keep the core independent of any CLI or provider. Favor shared scripts and a shared skill with explicit runtime routing. Demand live evidence for capability claims, including fresh sessions, busy and idle delivery, upgrades and recovery. Record untested combinations openly.
