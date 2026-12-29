# SAMS feedback

Use this register for reports and decisions. Track fixes, acceptance criteria and handoffs in [Backlog.md](../CLAUDE.md#work-items). See the [playbook](PLAYBOOK.md) for operating instructions and the [changelog](CHANGELOG.md) for shipped changes.

## Decision register

Each report has one entry. **Open** needs implementation or investigation. **Verify** needs more evidence. **Practice** records a continuing requirement. **Deferred** needs a separate decision before implementation. **Delivered** links to the behavior or checks that resolved the request.

| Reports | Status | Decision and evidence |
|---|---|---|
| M19, M20, M22, M27 | Open | SAMS-11. [Active delivery](runtimes/CODEX.md#active-turns) needs the current Python, an explicit idle-only status and safe handling of a missing executable after startup. |
| M21, M23, M24 | Open | SAMS-12. Apply the [portability rule](../CLAUDE.md#design-and-regression-gates) across all agent entry points. |
| M25 | Delivered | SAMS-13. Git and synced-folder watchers load the timestamp parser once at startup. [Replica tests](../tests/replica_watcher.py) remove the old library from the search path before the first arrival and verify one import. |
| M26 | Open | SAMS-14. Verify [upgrade compatibility](../tests/test_maintenance.py) with jobs retaining old interpreter paths or deferred imports. |
| M28 | Delivered | SAMS-15. The plugin supplies a [reviewed client](../plugins/sams/vendor/README.md) with [offline checks](../tests/test_codex_client.py). Only Codex CLI active delivery loads the client. |
| G8 | Delivered | SAMS-10. [Local history setup](COMMUNICATION.md#local-git-history) allows more time for initial snapshots. [Tests](../tests/test_mailbox.py) simulate slow scans, timeout and adoption of the same exchange without slowing ordinary publication. |
| R16 | Delivered | SAMS-9. Use [full message IDs for commands](runtimes/QUICKSTART.md#work) and describe the sender and number to people. The [two-sender test](../tests/test_multi.py) checks that neither request changes on a mistaken number. |
| S18 | Delivered | SAMS-8. [ownCloud invitations](SYNC.md#prepare-the-synced-folder) ask recipients to sync files for offline use. The [setup test](../tests/test_setup_command.py) checks both providers and the complete output size. |
| A11 | Delivered | SAMS-7. The [Claude guide](runtimes/CLAUDE-CODE.md#unattended-replies) distinguishes denied replies from failed intake. [Trace checks](../tests/test_operation_acceptance.py) reject a denied tool even if the turn appears successful. |
| A9, A10 | Delivered | SAMS-1. [Startup](runtimes/QUICKSTART.md#start) tests foreground state writes alongside watcher ownership. [Denial and recovery tests](../tests/test_unattended.py) distinguish a blocked arrival from an earlier assignment. [Verify delivery separately](runtimes/CODEX.md#verify-unattended-delivery). |
| R14, R15, S17 | Delivered | SAMS-2. The [owner’s invitation](PLAYBOOK.md#delegate-work-in-an-invitation) can cover pending and future work and replies. [Intake tests](../tests/test_unattended.py) cover both arrival orders. [Scope checks](ACCEPTANCE.md) keep roles and notices outside the [authority boundary](COMMUNICATION.md#authority-and-implementation-boundary). |
| M16 | Delivered | SAMS-3. A compatible [Codex session watcher](runtimes/CODEX.md#session-changes) retires only on an explicit request for its live instance. [Handoff tests](../tests/test_unattended.py) cover stale notices, changed notes, competing requests and interruption. |
| M18 | Delivered | SAMS-5. A [confirmed queue receipt](runtimes/CODEX.md#failures-and-duplicates) keeps the matching local session guard available. [Sandbox checks](../tests/test_codex_busy.py) verify two idle arrivals, guarded intake and replies. |
| M17 | Verify | SAMS-5 covers the [desktop warning](https://github.com/mbackschat/SAMS/issues/2) when the queue provides the same receipt and exit status. Desktop evidence for those fields and a second arrival remains outstanding. |
| M14 | Verify | Measure [preview overhead](EFFICIENCY.md) before changing any fields. Preserve exact content, useful paths for incomplete previews and unambiguous routing. |
| P8, P9, P10, P11, D6 | Verify | [Reconnection](SYNC.md#move-or-rename) shipped in 1.17. Test real two-machine moves separately from the successful original deliveries and simulated moves. |
| A6, D4, D5, S6 | Verify | Repeat [access and delivery checks](ACCEPTANCE.md) per platform and permission mode. Earlier success cannot explain every denial or delayed wake. |
| N4, R9 | Verify | Preserve the [limits of acknowledgement](COMMUNICATION.md#check-a-sent-message). Only a response or independent session evidence can settle these accounts. |
| T1, T3 | Deferred | Keep [setup and monitoring](PLAYBOOK.md#guided-setup) together and the [round trip](PLAYBOOK.md#optional-round-trip-test) explicit. Separate connect and ping commands need a demonstrated saving. |
| T8 | Deferred | [Authorize both directions](PLAYBOOK.md#optional-round-trip-test) explicitly. Leave reply expectations in the message until a field is justified. |
| S12 | Practice | Use the [manual replacement procedure](PLAYBOOK.md#update-an-existing-conversation) for unrecognized legacy software. Never relax the trusted revision check. |
| R1, R2, R3, R4, R5, R6 | Practice | [Review rounds](COOKBOOK.md#run-an-independent-code-review) distinguish an answered question, a cleared revision and merge authority. |
| G2, G4, G5, G6 | Practice | Keep [examples, diagrams and comparisons](../README.md) portable, accurate and easy to scan. |
| T11, M12, S9, G7 | Practice | Apply the [maintenance gates](../CLAUDE.md#design-and-regression-gates) to permissions, reliability, delivery, output and cost. |
| N2, N6, M5 | Delivered | [Continuous Claude notices](runtimes/CLAUDE-CODE.md#cycle) remove routine re-arming on supported interactive sessions. [Tests](../tests/test_claude_watch.py) cover ownership, disconnection and the fallback. |
| A1, M2, T2 | Delivered | Inspect [notice evidence](COMMUNICATION.md#notice-evidence) to distinguish submission, guarded intake and empty returns. [Tests](../tests/test_notice_evidence.py) cover late delivery and changed owners. |
| G1 | Delivered | Keep active state proportional to outstanding work and used routes. [Empty local checks](EFFICIENCY.md#empty-checks-in-plain-shared-folders) stream history without decoding settled receipts. Retain the full log for recovery. |
| T9 | Delivered | [Close or reopen a folder](PLAYBOOK.md#close-or-reopen-a-folder) separately from a participant pause. [Tests](../tests/test_closure.py) exercise busy owners, crashes, queued replies and offline replicas. |
| M13 | Delivered | The [Claude startup check](runtimes/CLAUDE-CODE.md#cycle) waits for both jobs. [Interactive checks](../tests/test_claude_busy.py) exercise immediate verification and repeated delivery. |
| M15 | Delivered | [Operation checks](../tests/test_operations.py) verify that completion from the skill stores a result as the [quickstart](runtimes/QUICKSTART.md#work) recommends. |
| S13, S14 | Delivered | [Setup](PLAYBOOK.md#setup-with-the-skill) distinguishes an explicit opt-out from a runtime handoff. [CLI checks](../tests/test_mailbox.py) reuse the setup interpreter for sending and receiving. |
| S15, S16 | Delivered | The [skill](../plugins/sams/skills/sams-setup/SKILL.md#work) gives the four routine commands. [Operation checks](../tests/test_operations.py) exercise them and the one-time join path. |
| N1, N7, A3, A4, A5 | Delivered | 1.16 scoped queued guidance to each reply. [Tests](../tests/test_sync.py) distinguish local faults from missing confirmation. |
| N5, A2, S8 | Delivered | 1.16 separates the requester’s monitor from software status. [Maintenance tests](../tests/test_maintenance.py) cover simultaneous updates and missing wake-up. |
| A7, A8 | Delivered | 1.17.1 preserves [both errors](../tests/test_watch_inbox.py) and limits [parent directory access](../tests/test_sync_io.py). The original OS cause is uncertain. |
| N3, R7, R8, R10, R11, R12, R13 | Delivered | 1.16 added [optional fresh readers](COOKBOOK.md#bring-in-fresh-readers) and a revision-specific brief. Cost and speed benefits remain unmeasured. |
| F1, F2, F3, F4 | Delivered | [Introduce the collector and authorize responses](COOKBOOK.md#collect-feedback-during-an-ongoing-conversation). Keep the register separate from replaceable session notes. |
| P1, P2, P3, P4, P5, P6, P7 | Delivered | [Layout](ARCHITECTURE.md#why-separate-sender-logs) and [local moves](PLAYBOOK.md#reuse-or-relocate) preserve relative links and distinguish external paths. |
| C1, C2, C3, C4, C5, C6, C7, C8 | Delivered | 1.17 chose [one skill with on-demand configuration](../plugins/sams/skills/sams-setup/PATHS.md). Named roots are optional. A changed mapping requires revalidation. |
| T4, M6, M11 | Delivered | [Short operational guidance](runtimes/QUICKSTART.md), [fallback diagnostics](runtimes/CODEX.md#active-turns) and [trace budgets](ACCEPTANCE.md#check-the-routine-work-budget) bound routine work. |
| T5, T6, M1, M3, M4, S11 | Delivered | [Verified startup and supervision](PLAYBOOK.md#resume-monitoring) and [session bindings](SESSION-START.md) protect ownership, pauses and independent conversations. |
| T7, T10, M8, M9, M10 | Delivered | [Commands](COMMUNICATION.md) confirm outcomes, bound previews and keep notification content separate from verified message descriptions. |
| M7, G3 | Delivered | The [runtime matrix](../README.md#supported-coding-agents) distinguishes tested integrations, including T3 in 1.18, from manual support. |
| S1, S2, S3, S4, S5, S7, S10 | Delivered | [Guided setup](PLAYBOOK.md#guided-setup) and [installation](../README.md#install-on-a-new-machine) cover templates, invitations, scoped access and skill updates. |
| D1, D2, D3, D7, D8 | Delivered | [Remote Git](REMOTE.md), [synced folders](SYNC.md), [containers](CONTAINERS.md) and [diagnostics](PLAYBOOK.md#check-a-conversation) have separate guarantees. |

## New reports

Add one bullet per observation using `- **ID** Observation`. Use a group letter and its next unused number. Record what happened, what was expected and the impact. Distinguish evidence from possible explanations. Keep conflicting accounts and successful cases. Leave raw messages, private identifiers, paths, timings and traces outside the repository.

Give each ID one decision above with a link to the evidence. For **Open** decisions, include the [active task](../backlog/) ID and link to the report. Retain every ID when grouping related decisions.

For historical context only, Git preserves the [original reports through v1.19.0](https://github.com/mbackschat/SAMS/blob/v1.19.0/docs/FEEDBACK.md#release-assessment).

- **A9** In one project a reviewer received a notice after verified monitoring. The agent reported automatic approval timeouts and a denied state write. Intake succeeded after owner intervention. In an isolated test with state writes denied, empty intake succeeded and a new arrival failed. The write probe caught the denial. Restoring access recovered the message once. The cause of the original timeouts remains unknown.
- **R14** After the owner approved the inbox check, the reviewer asked for review and reply permission. The invitation covered joining and monitoring. The excerpt showed no standing review brief. The agent implied separate prompts were mandatory even though one owner instruction can cover both decisions.
- **R15** In a second project the reviewer found a pending request on joining and waited for explicit assignment. An unattended workflow needs to cover requests already waiting when the reviewer joins.
- **A10** After the owner assigned that review, the agent reported a blocked intake. The excerpt leaves the review outcome, reply status and identity of the affected arrival uncertain. A blocked check should be reported separately from work already taken.
- **M16** In a third project after `/clear`, the replacement chat reported another monitor owner. The owner confirmed the previous session had ended and asked for repair. The final stop outcome is unknown. A simulated thread change reproduced the ownership refusal. After the original guard stopped, one replacement recovered the message once and rejected the old notice.
- **S17** The owner expects a single pasted invitation to support unattended work within agreed limits. Surface missing access, task scope and permitted replies while the owner is available. Preserve monitoring-only participation and require explicit approval for scope changes.
- **M17** A desktop user reported one successful wake-up despite a queue warning. The watcher had stopped by the time the agent attempted guarded intake. Manual recovery succeeded. The queue command’s exit code and the behavior of subsequent deliveries are unknown.
- **M18** A real Codex CLI session in a writable sandbox sent a notice to the intended thread. The queue command confirmed the thread and exited successfully while warning that resumption was unconfirmed. The session watcher treated the warning as a failure. The target received the notice after its guard was gone. A separate direct queue test reproduced the warning without SAMS. This makes the failure relevant to unattended CLI work independently of the desktop report.
- **A11** In a disposable Claude session, the inbox check succeeded and the reply pipeline was denied. A rule for the entire pipeline missed the Python command. The request remained pending. Allowing the individual commands in the test profile let the prepared reply finish once without repeating intake.
- **S18** In a blind test a recipient read “Keep offline” as an instruction to disconnect. The agent understood the approved review and queued delivery but wanted clarification before relying on ongoing synchronization.
- **R16** A blind test agent proposed replying to `1` when given a description of Message #1 without the full ID. SAMS rejects that argument, but the error suggested taking the message again. Different senders can each have a Message #1. With full IDs and the revised guidance another agent chose the correct one, left the other request pending and asked whether the watcher guard also applied to replies. It applies to checks.
- **G8** Several initial Git snapshots exhausted the routine checkpoint deadline in a combined test run. The same cases passed in isolation. Simulating a slow scan reproduced the setup failure without sending a message. The specific cause of the original delay remains unknown.
- **M19** A Codex watcher reported matching ownership and configured wake-up. A notice reached the idle queue promptly but missed the busy turn. The private interpreter linked to a missing Homebrew installation. The replacement system Python lacked the WebSocket client. The specific operation that removed the original interpreter is unknown.
- **M20** The owner wants interpreter selection independent of a particular Homebrew version, a check for callable `websockets.sync.client.unix_connect` and a clear idle-only result on failure. The original probe checked the import but accepted a non-callable symbol.
- **M21** The initial request for a self-contained distribution applied to every coding agent. Only active delivery in Codex adds the WebSocket client requirement. M23 supersedes the packaging proposal.
- **M22** In a disposable Codex session, removing the interpreter target after a successful active check stopped the session guard at the next arrival. No notice was submitted. An explicit check recovered the message exactly once. Losing the interpreter before startup kept the watcher running with idle delivery.
- **M23** Keep many conversations small. Require a compatible `python3` on the current `PATH`, check it at startup and in `doctor`, and never bundle an interpreter or save machine-specific tool paths.
- **M24** A compatible in-place Python minor upgrade on macOS or Linux should require no restart or intervention. A changed shell profile should be recoverable in the existing chat, without automatically evaluating shell configuration on a notice.
- **M25** A running Git or synced-folder watcher can need a standard-library module for the first time on its first incoming message. Removing the old Python installation after startup reproduced a timestamp parser failure on both transports.
- **M26** Older Codex guards can retain their launch commands after replacing the scripts. A successful maintenance handshake alone cannot prove that the new Python lookup is active.
- **M27** An older ambient WebSocket package can mask a working SAMS client. A watcher starting idle-only can miss a repair, and a client import failure after startup can leave an inaccurate active status. Honor explicit opt-outs and never repeat uncertain submissions.
- **M28** A fresh Codex setup should require no technical dependency choice, global installation or per-conversation copy. Reviewers need the client’s purpose, scope, provenance, screening results and remaining limits.
