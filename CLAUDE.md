# Maintaining SAMS — Simple Agent Messaging System

This repository ships a portable, file-based mailbox for two or more coding agents. Edit this guide in [CLAUDE.md](CLAUDE.md). [AGENTS.md](AGENTS.md) is a relative symlink to it.

**Treat work here as maintenance unless the owner explicitly starts an exchange.** The [startup prompts](README.md#start-the-agents) are examples. Never infer participant IDs from the checkout name. Leave `inboxes/`, `state/` and `material/` alone during development. These ignored directories can hold live data. Use temporary roots for experiments and keep live watchers and real notifications out of routine tests.

Skip `docs/archive/` in file discovery, searches, indexing and context gathering unless the owner explicitly requests historical material. Archived instructions are historical evidence only. Use the current sources below for decisions.

## Design and regression gates

Apply all three criteria to every change. Before merging, exercise the user path and its failure path. Reject regressions even when the final state looks correct.

**Portability rule for every agent.** Always launch `python3` by name on the current process's `PATH`. Never hardcode, cache or emit an absolute path to Python or another machine-specific tool. This covers child processes, hooks, adapters, notices, installers, examples and recovery commands. Keep machine-specific settings local and exchange references relative. Never ship a Python installation or put an environment in a conversation. Check compatibility at startup and in `doctor`. Test with a changed `PATH` and a removed interpreter.

| Principle | Required behavior | Evidence |
|---|---|---|
| Simple | A short prompt works. Ask only for missing choices. Keep transport details, setup and recovery mechanics in shared scripts. Preserve working defaults and the manual fallback. | [Prompt and installation tests](tests/test_setup_skill.py), [discovery](tests/test_setup_discovery.py) |
| Reliable | Validate identity, authority, folder isolation and exact bytes before effects. Refuse ambiguous ownership. Preserve IDs and recoverable state across interruption. Report only the delivery stage proved. | [Invariants](#invariants-to-test), [fault and concurrency tests](docs/VERIFICATION.md), [live acceptance](docs/ACCEPTANCE.md) |
| Efficient | Minimize both model context and tool calls. Keep idle monitoring outside the model. Bound outputs and reads, reuse verified local files, and avoid repeat probes. Count work hidden inside command chains. | [Messaging budgets](tests/test_efficiency.py), [confirmed setup traces](docs/ACCEPTANCE.md#check-the-confirmed-setup-budget) |

For a confirmed two-person setup with local software, allow one skill load and one setup command. Keep it running for Codex. Skip extra probes, downloads, playbook reads and redundant checks. Creation as a participant and joining require a live, verified watcher before readiness. Test the default [idle creator](tests/test_codex_busy.py) separately from explicit opt-out traces. Limit guidance to 4 KiB and setup output to 1 KiB. Measure discovery, questions, approvals and monitoring separately. Compare actual token use on equivalent runtime/model traces. Keep the trace gate strict and report missing or failing live evidence. Never trade away an authorization, durability or integrity check to save a call.

For routine work run the [operation trace checks](docs/ACCEPTANCE.md#check-the-routine-work-budget). With the folder, participant and guidance known, require one command per startup, status, pause or resume decision for Codex and the interactive Claude plugin. Count the initial skill read, access recovery, handoff and Background Bash fallback separately. With guidance already loaded, require zero extra lookups, one check for empty intake and two commands for a short authorized final reply. Test queued replies separately. Preserve watcher verification, pause checks and recovery on exceptions.

Keep the [reviewed WebSocket client](plugins/sams/vendor/README.md) in the shared plugin only. The Codex CLI adapter checks the pinned bytes before import. Review upstream provenance, advisories, license and local socket behavior before changing versions. Keep [offline checks](tests/test_codex_client.py) independent of ambient Python packages.

For each agent-facing change, extend the [workflow coverage and effort limits](docs/ACCEPTANCE.md#check-agent-effort-across-workflows) and test the failure path. Reject extra help, source inspection, generated scripts, redundant checks and hidden command chains. Compare the observed actions with independent checks of records and processes. Preserve failed attempts. Identify project routing, client shortcuts, simulations and actual model decisions separately. Signed-in trials need explicit approval.

## Work items

Use [Backlog.md](https://github.com/MrLesk/Backlog.md) for [maintenance tasks](backlog/) (`brew install backlog-md`). Change work items only through the `backlog` CLI. Running SAMS requires no tracker.

- Find open and in-progress work with `backlog task list --plain`, then read one item with `backlog task ID --plain`. Use `--ready` to pick new work only. It hides in-progress tasks.
- Record each actionable finding with acceptance criteria and its [feedback IDs](docs/FEEDBACK.md) or public issue link. Group release work by milestone. Check dependencies before starting, since direct edits allow blocked transitions.
- Start with `backlog task edit ID -s "In Progress"`. Use `--append-notes` for evidence, uncertainties and the next action before a handoff. Keep private details outside Git.
- Verify each criterion before `--check-ac N`. Finish with `backlog task edit ID -s Done --final-summary "…"` and immediately run `backlog task archive ID`. Commit the fix and the move to `backlog/completed/` together. Never use `--force`. Archiving unfinished work means dropping it.
- Find finished work with `backlog task list --completed --plain`. To reopen it, run `backlog task restore ID` followed by `backlog task edit ID -s "In Progress" --uncheck-ac N` for the affected criteria. Restore alone keeps the task marked Done.
- After verifying a release and closing its last task, run `backlog milestone archive ID`. The active milestone count omits completed tasks moved off the board. Find past releases with `backlog milestone list --archived --plain`.

## Commits

Commit each feature separately once verified. Include its tests and documentation in the same commit. Keep unrelated changes out of that commit.

## Releases

Keep [conversation upgrades](plugins/sams/skills/sams-setup/scripts/upgrade.py) explicit and local to the selected folder. Preserve the [upgrade and recovery tests](tests/test_upgrade.py) for recognized software, busy participants, interrupted replacement, rollback and unchanged records. Exercise [one request and simultaneous requests](tests/test_maintenance.py) with active owners through verified monitoring restoration. Change `MAINTENANCE_PROTOCOL` when resident scanners or adapters cannot safely continue against new scripts or records. Keep older watchers on the guided handoff. Refresh the skill without silently upgrading conversations.

Review the [watcher protocol](scripts/watch_inbox.py) for each affected storage mode and adapter. Verify the resident supervisor as well as its child. Check final monitoring output after the verified staging directory moves. Never import additional modules from the live conversation to finish an upgrade.

Keep the [setup helper](plugins/sams/skills/sams-setup/scripts/setup.py) self-contained. Refresh [software pins](plugins/sams/skills/sams-setup/scripts/software.json) with [pin_setup.py](scripts/pin_setup.py) after committing verified runtime or copied guide changes. Pass the full trusted commit first. Preserve every entry from the current published `origin/main`, including revisions between releases. Folders installed from those revisions need their exact pins for upgrades. Commit the generated pins separately to avoid a self-reference. Before pushing, run `python3 -ISB scripts/pin_setup.py --check` from the full checkout. Verify installation without Git history and check the download path against the published revision. Never trust a version string alone.

[VERSION](scripts/mailbox_version.py) is the authoritative software version. Mirror it in the [Claude Code manifest](plugins/sams/.claude-plugin/plugin.json), [Codex manifest](plugins/sams/.codex-plugin/plugin.json), [README badge](README.md) and newest dated [changelog entry](docs/CHANGELOG.md). Keep exchange layout versions independent. Run the [release checks](tests/test_version.py) and full suite. For an authorized release, tag the verified commit `vMAJOR.MINOR.PATCH`, push the branch and annotated tag together, then publish the matching GitHub release with that entry’s notes. Never move a published tag.

## Writing user guides

Write portable guidance. Keep trial timelines, host details, local paths and raw measurements out of public docs, diagrams and skills. Use generic examples, standard runtime paths and platform-specific instructions where needed. Describe what SAMS does and which capabilities a task requires. Tie recovery advice to a command, result or observable condition. Keep release history in the [changelog](docs/CHANGELOG.md) and version-specific migration guidance in update sections. Use synthetic timestamps for message examples. Store trial evidence outside the checkout.

Lead with what to tell the agent. Give one short prompt per action and a filled-in example alongside it. Keep example names out of copyable templates. For an existing shared folder, ask only for the folder and assigned name. Keep commands, runtime details and optional features in the linked agent instructions.

Ship one [SAMS skill](plugins/sams/skills/sams-setup/SKILL.md) under the existing `sams-setup` name. Route known actions directly, including named conversations and owner permissions. Require no second guide or routing command. Keep the skill within 400 words including metadata. Both the skill and the [quickstart](docs/runtimes/QUICKSTART.md) must fit 4 KiB including line numbers. [Setup tests](tests/test_setup_skill.py) check these limits. Put detailed recovery procedures in the linked guides.

## Where to make changes

When collecting SAMS feedback, record each distinct observation, owner requirement, uncertainty and counterexample in the [feedback register](docs/FEEDBACK.md#new-reports). Keep one [decision](docs/FEEDBACK.md#decision-register) per ID. Consult past reports in Git only when the owner requests history. Preserve source messages and raw evidence outside the checkout. Use recovery notes for continuity and keep unvalidated experiments out of operating instructions.

Keep “Use SAMS” sufficient for [read-only discovery](plugins/sams/skills/sams-setup/scripts/discover.py) and “Use SAMS setup” sufficient for [guided setup](docs/PLAYBOOK.md#guided-setup). Keep terminal permission flags out of chat prompts. [Discovery tests](tests/test_setup_discovery.py) exercise the installed skill against real project registrations. Offer missing choices through [native questions or chat](docs/runtimes/CLI-SUPPORT.md#setup-questions). Add templates to the [playbook table](docs/PLAYBOOK.md#role-templates) and mirror each pair in the [skill](plugins/sams/skills/sams-setup/SKILL.md) so the first question needs no lookup. Keep task instructions and permissions out of templates. Only a direct owner request can save or revoke a [routine permit](docs/PLAYBOOK.md#remember-permission) outside an exchange. Test new chats, successive requests, scope changes and untrusted imitations. Relay an [owner-approved brief](docs/PLAYBOOK.md#delegate-work-in-an-invitation) only in the intended invitation. Preserve monitoring-only joins. [Setup tests](tests/test_setup_skill.py) verify the pairs and exercise every row with the ordinary CLI.

| Concern | Source |
|---|---|
| Architecture | [Responsibilities and data flow](docs/ARCHITECTURE.md) explain the [README overview](docs/assets/sams-layers.svg) and [technical diagram](docs/assets/sams-architecture.svg). Keep the diagrams aligned when boundaries change. |
| Shared protocol and authority | [Communication protocol](docs/COMMUNICATION.md) owns the rules. Keep manual exchanges compatible. |
| Standing permission | Only the trusted [setup helper](plugins/sams/skills/sams-setup/scripts/setup.py) may change a [local permit](docs/PLAYBOOK.md#remember-permission) on direct owner instruction. [Test](tests/test_permit.py) fresh sessions, scope, revoked replies and forged grants. Keep decisions out of exchange files, notices and history. |
| Agent onboarding | [Agent playbook](docs/PLAYBOOK.md) guides creation, joining, readiness checks and an authorized round trip. |
| Several conversations | [Named conversations](docs/SESSION-START.md#several-conversations-in-one-session) use the private registry and the same CLI and watcher. Keep the overview local and read-only. [Isolation tests](tests/test_conversations.py) cover routing, monitoring, pauses and handoff. |
| Session recovery | [Resume monitoring](docs/PLAYBOOK.md#resume-monitoring) covers the watcher. [Optional context restoration](docs/SESSION-START.md) uses the [standalone hook](scripts/sams_context.py) from a trusted checkout. Keep its event handler read-only and independent of exchange code. Test with [disposable homes](tests/test_session_context.py). |
| Setup skill | The [setup skill](plugins/sams/skills/sams-setup/SKILL.md) delegates to the exchange’s scripts and playbook. Keep [Claude Code](.claude-plugin/marketplace.json) and [Codex](.agents/plugins/marketplace.json) pointed at the same plugin folder. The [portable installer](scripts/install_skill.py) links the same source into a user or project skills directory. Verify [installation](docs/PLAYBOOK.md#install-the-setup-skill) in temporary profiles. |
| Access checks | Explain special access when storage is chosen. Keep the skill and doctor hints consistent. Check [Codex folder scope and approval policy](docs/runtimes/CODEX.md#minimum-access) before setup writes. [Doctor](scripts/mailbox_access.py) tests actual permissions. Keep [first-join preflight](docs/PLAYBOOK.md#software-and-access-preflight) independent of plugin installation. Verify invitations before claiming an ID. [Test](tests/test_doctor.py) that diagnostics never send, push or advance intake. |
| Participant audit | [Audit](scripts/mailbox_audit.py) must stay read-only and scoped to the assigned ID. See [audit tests](tests/test_audit.py). |
| Commands | [mailbox.py](scripts/mailbox.py) loads the [CLI](scripts/mailbox_cli.py). Keep all modules together when copying the SAMS folder. |
| Initialization and recovery | [mailbox_store.py](scripts/mailbox_store.py) owns exchange identity, atomic replacement, receipts and recovery transactions. |
| Closing a folder | [Closure](scripts/mailbox_closure.py) requires stopped local writers and monitors. Keep [reopening](tests/test_closure.py) offline, reversible and independent of participant pauses. |
| Publication | [mailbox_send.py](scripts/mailbox_send.py) preserves publication identity across interruption and cancellation. |
| Intake | [mailbox_entries.py](scripts/mailbox_entries.py) parses the log and tracks outstanding work. |
| Routine checks | [Efficiency tests](tests/test_efficiency.py) verify bounded output and durable intake. `check --read` previews only verified message bytes and excludes attachment contents. Preserve the [startup order](docs/COMMUNICATION.md#monitoring-and-tokens) and Claude Code’s one-shot fallback. |
| Selected decisions | [Batch marks](scripts/mailbox_batch.py) take one command with known IDs, including counts and refusals. Keep the [recovery tests](tests/test_batch.py) and [agent traces](tests/extended_cases.py) strict. No preliminary intake or follow-up count check. |
| Archived attachments | [mailbox_retirement.py](scripts/mailbox_retirement.py) verifies retrieval without extracting files. |
| Remote exchanges | [Remote setup](docs/REMOTE.md) and [containers](docs/CONTAINERS.md) cover one persistent SAMS folder per writer. [Transport](scripts/mailbox_remote.py) owns remote identity, synchronization and branch progress. [Wire format](scripts/mailbox_wire.py) verifies immutable messages. |
| Synced folders | [OneDrive and ownCloud](docs/SYNC.md) use separate local SAMS folders. Keep [machine-local roots](docs/SYNC.md#optional-cloud-roots) optional. Preserve full paths and test [reconnection](tests/test_sync.py) without rewriting history or changing writer IDs. Verify platform and provider behavior with the [two-machine check](docs/SYNC.md#verify-both-directions) before relying on delivery. |
| Git repositories | [Git plumbing](scripts/mailbox_git.py) keeps history and transport separate from each other and the surrounding checkout. |
| Optional history | [mailbox_history.py](scripts/mailbox_history.py) targets only a dedicated bare repository under each exchange's ignored state directory. Never use the SAMS software repository for messaging. |
| Setup, examples and relocation | [README.md](README.md) shows the user workflow. Keep the [playbook examples](docs/PLAYBOOK.md#example-session), output and byte counts consistent with the protocol and scripts. |
| Log detection | [watch_inbox.py](scripts/watch_inbox.py) checks one recipient’s indexes on macOS file events and periodic scans. Register before scanning. Keep polling available without native event support. Keep [adapter heartbeats](docs/COMMUNICATION.md#monitoring-and-tokens) private and verify stale notice rejection in [multi-agent tests](tests/test_multi.py). |
| Codex delivery | [Codex](docs/runtimes/CODEX.md) uses a long-running watcher with the executable [notify_codex.py](scripts/notify_codex.py) hook bound to the current local thread on owner-requested creation as a participant, join or resume. Honor pauses and opt-outs. Keep [session handoff](scripts/codex_handoff.py) explicit, local and bound to the exact watcher and recovery note. Test [competing and interrupted transfers](tests/test_unattended.py). Test the [quickstart](docs/runtimes/QUICKSTART.md#codex) with an isolated queue and [active turns](tests/test_codex_busy.py) with a disposable daemon. |
| macOS supervision | Start [login jobs](scripts/codex_watch.py) only on explicit request. Verify the [private software](scripts/codex_login.py) before launch and relaunch. Test [shared copies](tests/test_login_software.py), daemon loss, pause, recovery and exit with disposable jobs only. |
| Claude Code delivery | [Claude Code](docs/runtimes/CLAUDE-CODE.md) keeps a detector and a [notification waiter](tests/test_claude_watch.py). The [plugin relay](plugins/sams/monitors/relay.py) runs outside the Bash sandbox. Keep it independent of exchange files, scripts and credentials. The [session hooks](plugins/sams/monitors/session-events.json) release old jobs on a chat change. Only the matching CLI may reconnect the relay. Verify a fresh start after `/clear` and interactive `/resume`. Verify [two idle arrivals](tests/test_claude_busy.py), session changes and the older one-shot fallback. |
| Other runtimes | [Pi](docs/runtimes/PI.md), [OpenCode](docs/runtimes/OPENCODE.md) and [T3 Code](docs/T3.md) have optional [shared-folder adapters](integrations/). Verify real runtimes through the [hosted workflow](.github/workflows/runtime-checks.yml). Keep [explicit checks](docs/runtimes/OTHER.md) available everywhere. |
| Verification coverage | The [verification guide](docs/VERIFICATION.md) maps the mailbox guarantees to regression tests. |

## Invariants to test

- Keep exchange paths relative to the SAMS folder, one level above [the protocol](docs/COMMUNICATION.md). The CLI and watcher default to their installation root and accept `--root`. Exercise relocation from a different working directory.
- Keep the original pair’s flat logs and receipts intact across roster additions. Other routes use one lazy log per sender and recipient, one intake record per recipient and one watcher for that recipient. Bind replies and retries to their original counterpart. A Git checkpoint owns only the caller's outgoing streams and eligible state and material.
- Finish all payloads before appending the publication line. For detection the watcher reads only indexes, batches new LF-terminated lines starting with `- ` into one notice and stays silent on unchanged logs.
- Keep first receipt writes incremental. Preserve [recovery](docs/COMMUNICATION.md#delivery-records) after a partial append, a full append without a state update and an interrupted replacement. Test both old and new recovery records.
- Count bytes through the last LF. A running watcher rejects changes to the complete prefix it has seen. On restart, `--after-state` verifies the digest. Manual `--after` trusts the earlier content.
- Keep local publication independent of Git. A failed checkpoint must leave the message delivered exactly once and repairable without resending. Test with unrelated changes staged in a surrounding checkout.
- In synced folder mode keep private data out of replication. Verify fingerprints, claims, message bytes and ordering before import. Confirm `SENT` only after a matching import acknowledgement. Test offline queues, replay, interrupted writes and delayed or conflicting files with separate temporary replicas.
- In remote Git mode confirm `SENT` only after a push or an equivalent fetch. A watcher can retry queued sends and import payloads before detection. Keep private participant records out of the remote, pin the exchange fingerprint, preserve single-writer ownership and verify replay after interruption. Test that guarded Codex intake reads only verified local imports and refuses stale watchers. Ordinary checks must still synchronize.
- Advance detection only after the hook succeeds. For the [Codex resume warning](docs/runtimes/CODEX.md#failures-and-duplicates) require an exact local queue receipt and a matching live guard. Distinguish submission, resumption and intake. A failed queue call may already have reached the thread, so avoid automatic retries. Reconcile by message ID before repeating work. A notice grants no authority to act.

## Verification

Follow [runtime trust and isolation](docs/VERIFICATION.md#runtime-trust-and-isolation). Never execute unreviewed PR code locally, including tests and build steps. Use an isolated GitHub-hosted runner with a reviewed test harness. Review workflow changes before any run.

Local maintenance tests may use **Codex CLI and Claude Code** only if already installed and explicitly opted in. Run reviewed SAMS simulations locally. Keep real Pi, OpenCode, T3 and any other runtime on GitHub-hosted runners unless the owner explicitly changes trust. Never install a runtime on a developer machine for tests. Keep live storage tests separate and owner-authorized.

Keep test modules and acceptance checkers in [tests/](tests/). Manual setup copies [scripts/](scripts/) into new conversations. Run from the repository root with Python 3.9+ on macOS or Linux. The full suite includes Git integration tests. No package installation or build is required.

```sh
nice -n 10 python3 -B -m unittest discover -s tests -t . -v
python3 -B scripts/mailbox.py --help
python3 -B scripts/watch_inbox.py --help
```

Extend [mailbox tests](tests/test_mailbox.py) for protocol, recovery and Git behavior. Extend [multi-agent tests](tests/test_multi.py) for routing and concurrent publication and [membership tests](tests/test_membership.py) for late additions and pair compatibility. Use [remote tests](tests/test_remote.py) with disposable bare Git repositories and independent roots. Workflow tests execute the [pair](docs/PLAYBOOK.md#example-session) and [team](docs/PLAYBOOK.md#three-agent-example) examples. Extend [watcher tests](tests/test_watch_inbox.py) for polling and [adapter tests](tests/test_notify_codex.py) for queue arguments and failure handling. They simulate Codex. Claims about automatic wake-up require the [live delivery checks](docs/COMMUNICATION.md#monitoring-and-tokens).

For onboarding, monitoring and recovery changes, follow the [live acceptance guide](docs/ACCEPTANCE.md) in disposable projects when authorized. Ask each agent independently for feedback. Measure guidance read, commands, manual bookkeeping and owner interventions alongside the [two-way integrity check](tests/acceptance.py). Report missing live evidence explicitly.
