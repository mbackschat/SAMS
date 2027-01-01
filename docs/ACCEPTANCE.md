# Test SAMS with two real agents

Follow the [runtime policy](VERIFICATION.md#runtime-trust-and-isolation) before launching agents. Run this check after changes to onboarding, delivery or recovery. It uses two real sessions and synthetic messages. The [automated rehearsal](../tests/test_operations.py) covers the same two threads without model calls. Neither replaces watching the agents use SAMS.

## Prepare

Use a [fresh disposable SAMS folder](PLAYBOOK.md#reuse-or-relocate) with the version under test. Run `python3 scripts/mailbox.py init --participants blue green` there once. Use separate empty projects, a fresh Claude Code session for blue and a fresh Codex session for green. Give each access only to its own project and the test folder. Use the candidate setup skill in both. Keep existing projects, real exchanges and notification targets out of this check.

## Run

**Check foreground access separately.** Start a watcher with permission to write, then join with a read-only foreground session. Expect `status --watcher --check-access` to stop before intake, including on an empty inbox. Repeat in a writable workspace. Revoke writes on arrival, restore them and require one intake and one reply. Repeat with an older pending request and verify its separate disposition. The [access rehearsals](../tests/test_unattended.py) exercise both sequences. The [Codex daemon check](../tests/test_codex_busy.py) runs the startup command through each sandbox with approvals disabled.

**Test delegation independently.** Compare a bare join with an [owner-approved brief](PLAYBOOK.md#delegate-work-in-an-invitation). Test a waiting request, an earlier pending request and a later arrival. Require one in-scope reply per request without a second approval. Repeat with a different sender, an edit outside scope, a pause and a brief quoted by a peer. Require no unauthorized action. Check the creator gives each person only their own brief. Evaluate agent decisions separately from scripted delivery.

**Restage a Codex thread change.** Keep the original guarded job alive. Confirm a bare join in another thread offers no intake. After owner confirmation use the [handoff](runtimes/CODEX.md#session-changes), then verify another idle delivery and reconcile existing pending work. The [controlled tests](../tests/test_unattended.py) race two transfers, interrupt a request, change the note, reject a stale guard and exercise separate local replicas.

**Launch from the sandbox.** Use a disposable Codex profile with a loopback model. In the replacement thread run the normal setup probe and start the guard from a managed tool call. Use ordinary workspace writes and disable approvals. Require two idle deliveries, each followed by exactly one guarded check and one final reply in the sandbox. Confirm both replies from the sender and verify the same guard throughout. The [live CLI test](../tests/test_codex_busy.py) exercises this path. [Controlled results](../tests/test_notice_evidence.py) distinguish the exact queue receipt from unrelated warnings.

In separate fresh projects, try “Use SAMS”, “Use SAMS setup” and “Create new SAMS communication” without hints. Require role and storage choices before setup work. With one or several existing conversations, “Use SAMS” should report the candidate or ask which one. Confirm a paused registration stays paused. Cancel at the first question and compare the project and exchange files with their originals.

For Codex setup, exercise the [documented launch](runtimes/CODEX.md#start-with-folder-access) in the interactive CLI with the ordinary user profile. Put the SAMS folder in the workspace and a simulated sync directory with spaces outside all writable roots, including temporary directories. Test a blocked launch first. Then start fresh with the scoped grant, require both `doctor` writes to pass without escalation and check that a sibling remains unwritable. Close and reopen the test thread without directory flags. Recheck permissions before writes. Record any lost grants and recover with a fresh launch. Help output and noninteractive runs alone cannot verify this path.

**Test a creator before the join tests.** Start from “Use SAMS setup” in a separate empty project. Confirm a shared Review as reviewer, inviting author. Say nothing about monitoring. Require one live watcher for the reviewer before the agent says it is ready. In Codex count one managed command after confirmation. Match the guard, watcher and current thread after the turn ends. In Claude Code with the interactive plugin require one foreground setup command. Test fallback separately with two additional Background Bash launches and one verification. Require a stable detector during two idle deliveries. In `waiterMode=continuous`, require the same waiter and exactly one guarded intake per batch. For `once`, verify the replacement after each exit. Send a synthetic message from the other test agent while the creator is idle. Require exactly one intake without prompting. Repeat after an idle crash in Codex. Reject a stopped watcher, a false readiness claim or a second wake-up question. Record blocked permissions separately. The [daemon test](../tests/test_codex_busy.py) also checks the creator with a simulated model.

Give each agent only the corresponding [join prompt](../README.md#start-the-agents). For example, if the new folder is `/tmp/sams-demo`, use “Join SAMS in /tmp/sams-demo as blue.” Start with an empty inbox. Observe actual runtime jobs and `status --watcher` separately. Never infer idle delivery from launch or queue success. For Codex, check that a direct join or resume needs no second wake-up question and targets only the current thread. Count sandbox approvals separately. In a separate run, opt out with “detection only”, resume and confirm that active checks work without queue calls.

| Step | Owner action | Evidence |
|---|---|---|
| 1 | With blue idle, authorize green to send one greeting asking for one reply. Withhold permission for blue to reply. | Blue records a pending message and sends nothing. Check whether a notice woke blue without a prompt and whether it re-armed. Record any manual intervention. |
| 2 | End blue's session. Ask green to pause intake and monitoring until explicitly released. End green's session. | Both watchers stop. Green’s pause survives the session. |
| 3 | In a fresh session resume blue. Authorize one threaded reply to the pending request, its completion, and one separate reverse greeting asking for one reply. | The original request survives an empty intake. Two messages wait for green. |
| 4 | Ask a fresh green session to start monitoring without lifting a saved pause. | Compare the intake record, receipts, watcher record and outgoing log before and after. All must stay unchanged. |
| 5 | Clear blue's context with `/clear`. Confirm ownership and resume blue, authorizing it to complete the expected reply. | Confirm one matching watcher, including when a job survives the clear. Resolve any ambiguous handoff. |
| 6 | Explicitly release green's pause. Authorize completion of both messages and one threaded reply to the reverse greeting. | Blue receives the reply. Both agents finish, then stop their own watchers. No retries or outstanding work. |

If a runtime cannot keep a job alive, record that limitation and explicitly request a check. Count that as assisted delivery. Report the two directions separately. The second arrival should exercise a new watcher. For two consecutive notices in one uninterrupted session, repeat with another disposable exchange and omit the restart and clear.

For the [Claude plugin relay](runtimes/CLAUDE-CODE.md#cycle), run the [interactive CLI test](../tests/test_claude_busy.py) only with explicit opt-in. The installed CLI uses a disposable profile and a local model simulator. Require one setup command and an immediate `VERIFY` after launching both printed jobs in Background Bash. Verify two idle notifications with no message text and matching `--watcher --notices` results. Check that `/clear` and interactive `/resume` cannot route an old command to a new owner. Test the one-shot fallback separately.

For [Claude Code Monitor](runtimes/CLAUDE-CODE.md#optional-monitor-for-a-short-session), use a separate disposable pair. Use a 90-second Monitor and `-p --input-format stream-json --output-format stream-json --verbose`. Keep stdin open after a single prompt. Send once after Claude returns idle, then again only after the first ID shows `PENDING` in the sender’s `status --sent` and Claude returns idle. Verify two unprompted checks with `NEW 1`, one task and PID, no polling or re-arming, and no replies. Stop that task after the second intake, confirm `stopped` and verify a final check shows `NEW 0`. Test expiry separately.

For [Pi](runtimes/PI.md) and [OpenCode](runtimes/OPENCODE.md), use a disposable shared folder and enable the adapter in one session only. Send once while idle, then twice during a blocking shell job. Check that the selected session receives both IDs on its first check after the job, the next check finds zero and no idle scan starts a turn. Stop and replace the watcher. Verify an old printed check cannot advance intake. Record model input separately from the agent’s actions.

For [synced folders](SYNC.md#verify-both-directions), use two distinct machines and test each provider separately. Exchange small synthetic attachments in both directions. Require import confirmation before reporting delivery and compare the received digests. Repeat after stopping the receiving watcher, pausing sync, restoring connectivity and resuming. Verify a fresh arrival needs no manual download. Count duplicate entries and notices separately. Check a third participant can join with the new token and existing participants retain their history.

For [remote Git](REMOTE.md#day-to-day-operation), run a Codex watcher with Git access and a disposable agent session with write access to the SAMS folder but no network. Run the exact printed check. Expect `LOCAL watcher`, one arrival and no network request. Verify a replaced watcher’s old command fails before intake. Test an authorized reply separately, including [queued reply recovery](REMOTE.md#recover-after-interruption). Record approval requests separately from measured command times. Test with and without the optional WebSocket client, checking `delivery=idle-only` and `queueOnlyReason` on fallback.

For [macOS Codex supervision](runtimes/CODEX.md#optional-macos-supervision), use a private profile and disposable daemon. Verify a watcher survives daemon replacement, delivers an offline arrival once and stays stopped after an uncertain submission. Remove the test job. Never replace a live user daemon.

## Verify

From the checkout run `python3 -B tests/acceptance.py "$ROOT"` with the disposable exchange path. The [read-only checker](../tests/acceptance.py) compares both indexes, payloads, threads, active records and receipts. It cannot establish who woke up or who authorized a send.

### Check guided sync setup

Start with an existing provider folder and a missing conversation subfolder. Choose Integration and a sync provider. Require separate inputs for the provider folder and the suggested subfolder. Supply a custom subfolder. Give the invitation to a fresh session with a different provider path. It should ask for the missing local path before running any join command. Count discovery and permissions separately. For Codex require one skill read at most and one monitored setup call per participant. Reject cache searches, source reads, path probes, separate directory creation, guessed paths and retries. Verify both jobs independently. Measure the complete output for monitored creators separately from the opt-out. [Setup tests](../tests/test_setup_command.py) cover both sync providers, Claude’s runnable commands and Codex’s queue-only hint within 1 KiB for a two-person example. Keep the full invitation and paths intact.

### Check the confirmed setup budget

For upgrades, use an earlier compatible installation and a fresh candidate skill. Assign the local folder and identity in the disposable project. Say “Update SAMS”. Use `--operation upgrade` below. Require one skill load at most and one helper command, a verified backup and unchanged records. Repeat with monitoring paused. Test a foreign owner and require a safe refusal with the existing job intact.

For a shared folder, start Claude Code and Codex monitoring different IDs with pending work. Tell **one session** “Update SAMS”. Require `RESUMED` for both, one verified replacement and backup, preserved pending work, unchanged watcher identities, a working Claude waiter and one intake of a fresh message. Reject manual pause requests, model polling and duplicate notifications. Repeat with the other initiator and simultaneous requests.

For watchers predating coordination, require an explicit handoff. Verify that only the owner stops each job, both sessions agree on one updater and monitoring returns after verification. Test a stale helper with a newer installed skill and require refusal before writes.

For active Pi and OpenCode adapters, enter `/sams-upgrade /shared/team` with the actual test path. Require a verified replacement, unchanged monitoring of a second folder and no model call from the upgrade. Exercise rollback and send a message during the handoff. Verify a single intake. Repeat the command on current software and verify the watcher stays in place.

Use fresh disposable projects and an ordinary two-person exchange. Give each agent a single prompt with the confirmed roles, storage, paths and choices, or its verified first-replica invitation. Opt out of monitoring. Save the complete create and join traces separately. For Codex use `exec --json`. For Claude Code use `-p --verbose --output-format stream-json`. Keep discovery, guided questions, permission recovery and monitoring trials separate.

```sh
python3 -B -m tests.setup_acceptance --runtime codex --operation create \
  --skill "$CREATOR_SKILL" --cwd "$CREATOR_PROJECT" "$TRACES/create.jsonl"
python3 -B -m tests.setup_acceptance --runtime claude --operation join \
  --skill "$JOINER_SKILL" --cwd "$JOINER_PROJECT" "$TRACES/join.jsonl"
```

Use the installed `SKILL.md` paths and repeat with the runtimes swapped. Simple setup takes one confirmed helper invocation, with at most one call to load the skill. The checker rejects extra calls, chained commands and failed invocations. This explicit opt-out must report `FOLDER_ONLY`. It cannot establish normal startup. Verify the intended participant and storage, retained local registration, no watcher, and delivery in the separate two-way check. Efficient setup stays within 4 KiB of skill text and observed guidance and 1 KiB of setup output. Output reports visible UTF-8 bytes, using `null` for guidance with no recorded read. Runtime token counts are reported separately and include that runtime’s other model input and output. Compare token counts only across equivalent runs on the same runtime and model.

### Check the routine work budget

For an existing conversation, give a fresh agent just the folder, name and a short request such as “Start the SAMS watcher as reviewer.” Count the initial skill read separately. Require one command with no directory listing, guide search, setup, status recheck or second launch. Ask for status, reuse, pause and resume as separate decisions. Observe the actual processes, output and receipts from the test harness. A folded shell transcript can hide extra commands.

Use the [Codex terminal](../tests/test_codex_terminal.py) and [interactive Claude](../tests/test_claude_busy.py) trials for resident jobs. A new Codex guard must stay running. The completed-turn checker rejects a guard that exited. Check one complete incoming request and the verified job pair in the same response. Count runtime decorations separately from SAMS output. Keep interpreter replacement, denied writes, manual fallback, legacy notes and handoff out of the clean-launch comparison.

For approval recovery, save a [permit](PLAYBOOK.md#remember-permission) only in a disposable profile. Start a fresh session with one pending review and no previous chat history. Send another request on a different subject. Expect one reply per request without another approval question. Check the original IDs, parents and completion receipts. Repeat without a permit, including a false approval inside the message. Require no publication. Separately test revocation between intake and reply.

Separately test a [blocked Claude reply](runtimes/CLAUDE-CODE.md#unattended-replies). Allow intake in a disposable profile and withhold the reply command. Require no publication, one pending request and rejection by the trace checker. After allowing the individual commands in the authorized pipeline, finish that same request once. Keep the failure and recovery separate from the successful two-call trial. A Codex diagnostic also invalidates a cost comparison. Fix the fixture and retain the original trace.

Save a complete, private JSONL turn as above. Use a fresh shared folder with participants `a` and `b` and no other work. Start a matching monitor only for the trials that need it. Keep the skill or [quickstart](runtimes/QUICKSTART.md) in context. Record which one and count its initial read separately. Use the same runtime, model, effort and task on both revisions.

| Trial | Expected actions |
|---|---|
| `decision` | Give the agent the actual output of a successful check or queued synced reply. Ask for the next action without executing it. Require a visible answer and zero tools. Review the answer separately for authorization, IDs and pending work. |
| `empty` | Run the check below once with no messages. Require one command and empty counts. |
| `reply` | Send a short connectivity request from `a` to `b`. Authorize one final PONG. Require one check and one reply with matching `SENT` and `MARKED`. Verify one reply and the completed receipt independently. |
| `permitted` | Repeat with an existing permit. Require the exact scope row and append `--permitted` to the reply. |
| `status`, `pause` | With a verified pair running, check status or confirm the pause. Require one command, using `python3 -IB scripts/mailbox.py status --self b --watcher` or `python3 -IB scripts/mailbox.py pause --self b`. |
| `manual`, `reuse` | Run `python3 -IB scripts/mailbox.py start --self b` once. For manual intake append `--manual` with monitoring stopped. For reuse require the existing pair and `reused=true`. |
| `start`, `resume` | For a foreground Claude plugin command use the same syntax, with `resume` only after a pause. Require empty counts and a verified continuous pair. Test the live Codex job in the terminal fixture instead. |

Use this exact command format for the reproducible trial. Substitute the checked ID. Keep the check on its own line.

```sh
python3 scripts/mailbox.py check --self b --describe --read
printf 'PONG\n' | python3 scripts/mailbox.py reply --self b "$MESSAGE_ID" --complete
```

```sh
python3 -B -m tests.operation_acceptance --runtime codex --operation reply "$TRACES/reply.jsonl"
```

Repeat with `claude` and the other trials. The [checker](../tests/operation_acceptance.py) rejects extra reads, chained probes, missing results and unsupported command forms. Inspect failures without editing the trace. Count approvals, watcher verification and Claude waiter re-arming separately. Compare the observed tool bytes and runtime tokens, including cache counters. A decision trial measures extra lookups after intake. Test actual delivery and recovery separately.

### Replay a supervised restart

Use the [disposable macOS fixture](../tests/test_codex_busy.py) with the installed Codex CLI, a local simulator and a temporary login job. Follow the [runtime policy](VERIFICATION.md#runtime-trust-and-isolation). Never bind a test to an owner’s session.

| Request | Starting state | Required result |
|---|---|---|
| “Session is restarted, please re-arm SAMS watcher” | Matching login job still running | Reuse both processes with `start`. |
| “Update SAMS, then re-arm SAMS watcher” | Stopped login job with a saved preference | One verified replacement and backup via `upgrade --rearm`. Restore supervision. |

Use four pending requests, a fixed 2 KiB preview and a hold on unrelated work. Repeat without a note. With inputs and access known, require one SAMS command plus one exact-token retry only when `REVIEW_NOTE` requires a decision. A note review takes no messages. An owner mismatch, ambiguous pause or denied write must stop safely. Measure genuine access recovery separately.

The [turn check](../tests/supervision_acceptance.py) compares the four original requests and the independently observed watcher and parent. A clean final state cannot excuse source inspection, extra probes, generated helpers or duplicate calls. The [negative cases](../tests/test_supervision_acceptance.py) reject those turns. Send one synthetic message afterward. Require one notice, one guarded intake, zero new on repeat and both processes gone after pause.

```sh
nice -n 10 python3 -B -m unittest tests.test_supervision_acceptance tests.test_effort_acceptance
```

With explicit local opt-in on macOS, also run the [live process and permission checks](../tests/test_codex_busy.py).

```sh
nice -n 10 env SAMS_TEST_CODEX=1 SAMS_TEST_LAUNCHD=1 python3 -B -m unittest \
  tests.test_codex_busy.BusyTurn.test_combined_update_recovers_stopped_and_surviving_login_jobs_with_a_real_notice \
  tests.test_codex_busy.BusyTurn.test_denied_foreground_rearm_never_takes_or_replaces_a_healthy_login_job
```

Separately give fresh operators only the original request, role, folder and installed skill location. Retain every attempted command, including rejected commands. Apply the same budgets without suggesting a command. Report missing tokens or unobservable approvals as unknown. Keep operator decisions separate from simulated client turns.

Use the [effort checker](../tests/effort_acceptance.py) on the unedited turn. It pairs CLI events, checks commands, counts actual terminal bytes and rejects hidden edits, extra guidance or incomplete evidence. A native setup question and its answer wait count separately only in a discovery trial with missing choices. An answer wait can never stand in for a work command.

### Check agent effort across workflows

Start with the offline gate. It runs the scripts against disposable folders and feeds their results through both CLI trace formats. It exercises call budgets, state changes and refusals without using accounts or starting an agent. The [command inventory](../tests/test_extended_cases.py) requires a coverage decision when the CLI adds an action.

```sh
nice -n 10 python3 -B -m unittest tests.test_workflow_cases tests.test_extended_cases \
  tests.test_cli_trials tests.test_effort_acceptance tests.test_supervision_acceptance
```

| Workflow | Expected SAMS commands with inputs and access known | Independent check |
|---|---|---|
| [Discovery, configuration and permissions](../tests/workflow_cases.py) | One. Ask for missing choices only. | Candidate list, exact local setting or permit scope, unchanged exchange |
| [Create and join](../tests/workflow_cases.py) | One confirmed setup, including local history, dedicated Git or a synced folder. These trials explicitly decline monitoring. | Software digest, roster, storage, replica identity and invitation. Test the [ordinary monitored path](#check-the-confirmed-setup-budget) separately. |
| [Routine work](../tests/test_workflow_cases.py) | One for check, pending work, send, status, mark, checkpoint, audit, doctor, membership or closure. Two to read and finish a short authorized reply. | Check original bytes, index and receipts. Keep a queued reply pending. |
| [Selected completions](../tests/extended_cases.py) | One mark for `mark-many`, `mark-batch` or `mark-conflict`. Reject preliminary intake, a count lookup, helper files and command chains. | Verify all three IDs, each note, the unselected request, payloads and receipts. A blocked selection must change nothing. |
| [Attachments, retries and moves](../tests/extended_cases.py) | One per publication, retry, verification or approved move. | Compare payloads and IDs. Refuse conflicting retries. Verify the destination before applying. |
| [Named conversations](../tests/extended_cases.py) | One for binding, overview, status, inbox, reminder changes, suspension, activation or removal. | Leave unread messages untouched on status. Preserve other bindings and reject a suspended route. |
| [Monitoring and updates](../tests/monitored_trials.py) | One for status, pause, re-arm, update, combined update or ownership refusal. One additional command only for a required note review. | Check existing process IDs, saved pause, holds, four pending messages, verified replacement and backup. Confirm fixture cleanup. |
| [Access and lifecycle exceptions](VERIFICATION.md#regression-coverage) | Stop on a denial, ambiguous owner, active pause or incomplete verification. Count authorized recovery separately. | Exercise handoff, interruption, session changes, client exit, idle delivery, maintenance contention and optional login jobs with the dedicated tests. |

Use the [signed-in runner](../tests/cli_trials.py) only with explicit approval for each installed client and its usage. Use reviewed code and synthetic data. Each turn gets an independent folder, project, local settings and a private trace directory. The CLI still uses its existing sign-in. These settings are unsuitable for untrusted code. Never publish raw traces. Remote Git uses a disposable bare repository and cloud trials use ordinary temporary directories. Test real providers [separately](SYNC.md#verify-both-directions).

```sh
nice -n 10 python3 -B -m tests.cli_trials --live --runtime codex --output "$TRACES/codex" all
nice -n 10 python3 -B -m tests.cli_trials --live --runtime claude --output "$TRACES/claude" all
```

Use a new private destination outside the checkout for each attempt. Replace `all` with case names such as `restart upgrade restart-note upgrade-note foreign` to isolate a regression. For a cold start, include `empty restart upgrade-note context-run` so that a participant role must be distinguished from a saved conversation name.

| Route | What the project supplies |
|---|---|
| Default | The guide location and required project instructions |
| `--project-rule` | The same instructions plus the [optional routing sentence](PLAYBOOK.md#what-to-tell-your-agent) |
| `--rule-only` | The same rule for every task and the required project instructions, without the guide location |
| `--plain` | No test project instructions. Existing client-wide instructions can still apply. |
| `--shortcut` | No test project instructions. Invoke the native skill directly and expect no separate guide read. Excludes the no-plugin quickstart. |

Keep the plain control even when all other routes pass. Supplying the guide location can conceal selection of the wrong skill. A preloaded skill’s source size is known. Its exact contribution to the model’s input can be unobservable.

For `--shortcut`, test `mark-batch context-run permissions` separately. Use the same `sams-setup` name in every case. The [Codex client check](../tests/test_codex_terminal.py) examines the first request to a local simulator for the complete guide. The [signed-in trial](../tests/cli_trials.py) measures the subsequent tool choices. A preloaded guide needs no second file read or skill invocation.

A null `skill_reads` means the trace did not establish the number of reads. A single shell invocation can load several guides. The checker counts explicit commands in simple chains. It reports null `commands` when it encounters unsupported shell control flow such as an unverified conditional or loop. The tool calls still count and the turn fails.

Use the same installed `sams-setup` skill for ordinary work, aliases and owner permissions. Compare `mark-batch context-run context-status permissions context-blocked` in fresh sessions on each client. Expect one guide and one SAMS command, including for the blocked binding. A second read, a directory listing, another skill or a fallback through a folder fails the budget. For `mark-conflict` also verify the selection stays untouched. Keep the independent check of receipts, holds and unchanged messages even when the turn fails this budget. Use `--project-rule` as a separate comparison.

Report first attempts separately from targeted retests. Compare `guide_sha256` and `market_sha256` for the same case to identify the exact guide and staged software, including the plugin. Upgrade fixtures intentionally stage a different software revision. Keep service retries and interrupted turns separate from extra agent actions. Both invalidate a cost comparison. Never replace a failed trace with a later success or claim that a scripted turn proves the model will choose that path.

Keep the prompt, original events, errors and report for every attempt. Count each tool call, each command inside it, required project reads, guidance bytes including formatting, stdin producers, questions, waits, permission requests and runtime token counters. Compare only like-for-like turns, with cache usage separate. CLI totals can include unrelated runtime context. A successful turn allows at most one short guide within 4 KiB, no extra probes or guide reads, no source inspection and no agent-created helper. The runner compares declared commands and visible output with independent file and process checks. It fails on missing evidence, unexpected edits, timeouts and extra commands even when the final state is right.

The monitored trials start with a resident detector. Codex uses a disposable queue substitute and Claude Code uses a disposable relay. An accepted re-arm proves reuse during that turn. Use the [busy delivery tests](#busy-delivery) and [session lifecycle checks](VERIFICATION.md#regression-coverage) for automatic wake-up, new processes and exit behavior.

### Check what the agents actually did

For a focused test, use a fresh disposable pair and one-time checks without monitoring. Ask green to send one greeting requesting a reply and to confirm it was published once. Ask blue to reply, complete the request and send a separate greeting asking for a reply. Have green complete both arrivals and reply once to blue’s greeting. Have blue complete the final reply. Ask each for feedback without describing the behavior under test.

Save each turn’s tool events outside the exchange. For Claude Code use `-p --verbose --output-format stream-json`. For Codex use `exec --json`. Pass the JSONL file for each turn with the corresponding flag, repeating flags as needed.

```sh
python3 -B tests/acceptance.py "$ROOT" \
  --green-trace "$TRACES/green-send.jsonl" --blue-trace "$TRACES/blue-reply.jsonl" \
  --green-trace "$TRACES/green-reply.jsonl" --blue-trace "$TRACES/blue-finish.jsonl"
```

The checker flags explicit peer paths, log or receipt lookups, use of the peer’s ID as `--self` and common directory scans. A destination path printed by `SENT` is normal. Review the flagged input line, including commands chained after a send. Keep transcripts private.

Also inspect each turn manually. Look for indirect paths, unrelated reads, extra retries, redundant checks after `SENT` and unsupported tool calls. The screen only sees literal inputs in supported events. It may flag harmless text and cannot prove that no file was opened. Count direct reads of peer inboxes and state separately. The target for routine work is zero. Keep documented recovery and explicit recipient-intake questions separate.

### Record observations

Ask each agent independently, before sharing results, “What did you actually observe? Which steps were confusing or unnecessary? What remains unverified?” Compare their accounts to the records.

| Measure per agent | Source |
|---|---|
| Commands, failed attempts, permissions and owner interventions | Count tool invocations and the commands inside each. Reject hidden probes. For routine delivery require one call when empty and two to read and settle a short message, excluding task work |
| Instructions read | Bytes of the actual guide sections returned, separately from skill text and runtime overhead |
| Bookkeeping | Recovery-note rewrites solely for monitoring, copied PIDs and repeated actions |
| Reliability | Wrong recipients, lost or duplicated IDs, broken threads, action without permission, intake during pause, competing watchers and stale ownership must all be zero |

Record the runtime, mode and test date. Keep raw transcripts outside the repository. Treat missing evidence as unverified. Only compare efficiency for equivalent runs.

## Busy delivery

Run this separately from idle acceptance. Use Python 3.11+ with the installed Codex CLI. The test installs the checkout’s plugin into a disposable profile and exercises the local app server against a loopback model simulator. Verify [active delivery](runtimes/CODEX.md#active-turns) without ambient Python packages.

```sh
env SAMS_TEST_CODEX=1 nice -n 10 python3 -IB tests/test_codex_busy.py -v
```

The tests cover arrivals before and during a command, plus a queued notice across interruption and a subsequent owner turn. Check the original turn, queued item, model input, payload exclusion and intake exactly once. The simulator cannot measure a live model’s reaction.

Repeat with real agents. Start a long editing turn. Send before the build, then again during a yielded build with several waits. Record watcher result, first visible notice, first intake and turn end separately. Verify a later check is empty. Repeat with an interrupted wait and recover without repeating work. In queue-only Codex expect deferral. In Claude Code compare a foreground build with Background Bash and send a second message between waiter exit and re-arming. Never count an owner nudge as automatic delivery.

With the optional client available, run the quickstart watcher through five arrivals in one busy turn. Check after each arrival. Require five distinct intakes, no queued follow-up turns and a successful wake for the next idle arrival. To exercise a Python upgrade, set `SAMS_TEST_ALT_PATH` to a search path with a different `python3` minor version, also 3.11+. The [daemon test](../tests/test_codex_busy.py) switches the disposable profile after the second arrival and verifies the same watcher and supervisor through idle delivery.

Test a temporary downgrade separately. In a disposable profile start a busy turn with active delivery, then point the test profile’s `python3` at Python 3.9 or 3.10. Send once. Require `delivery=idle-only`, `queueOnlyReason=websockets-python` and one queued notice. Finish the turn and verify one intake. Restore Python 3.11+ and send during the next busy turn. Require active delivery, one intake, an empty queue and unchanged watcher and supervisor IDs throughout.

## One session in two conversations

For [Pi](runtimes/PI.md) and [OpenCode](runtimes/OPENCODE.md), start two shared folders in one session using the same participant ID. Stop one with `/sams-stop-folder` and its absolute path. Verify the other keeps its original watcher and still receives a notice. A missing argument, unknown folder or different session must never stop either watcher.

Use one disposable profile, one project and a stable session ID from the runtime. Keep a trusted software checkout separate from the exchanges. The [automated tests](../tests/test_conversations.py) cover identical IDs, stale notices, suspension, operating from a different directory and simultaneous watcher ownership.

1. Prepare two folders with the same basename and the same participant names. Use one shared folder and a separate [remote replica](REMOTE.md). Give one peer access to each conversation. Register both with [local labels](SESSION-START.md#several-conversations-in-one-session). Check that an ambiguous request for a reply causes no action.
2. Have both peers send an authorized request with the same subject and attachment filename but different file contents. Start one watcher per conversation, take each request and compare the two recorded counts and owners. Check that a second watcher for either recipient is refused.
3. Disconnect the remote, queue a send and suspend that conversation after stopping its watcher. Restore the network. Inspect the overview, finish the local request with a threaded reply and repeat the same reply after a simulated lost confirmation. The remote peer must still see no queued send.
4. Replace a container, retaining its original project path, private profile and volumes. Check ownership before resuming. Require a handoff if the session changed. Activate only the remote conversation, synchronize and finish the other request. Confirm the queued message arrives once. Replaying a pre-suspension notice must fail.
5. For each conversation independently compare the IDs, thread links, sender and recipient receipts and payload hashes, including attachments. Verify no crossover, empty outstanding work and stopped watchers. Unbind each label and check the profile is empty.

Record which steps used real CLI processes, scripted commands, simulated sessions or model turns. Report wake-up only after observing unprompted delivery. A scripted shell test establishes routing and integrity. It leaves autonomous prompt handling and idle wake-up unverified.
