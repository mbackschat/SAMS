# Test SAMS with two real agents

Run this check after changes to onboarding, delivery or recovery. It uses two real sessions and synthetic messages. The [automated rehearsal](../scripts/test_operations.py) covers the same two threads without model calls. Neither replaces watching the agents use SAMS.

## Prepare

Use a [fresh disposable bundle](PLAYBOOK.md#reuse-or-relocate) with the version under test. Run `python3 scripts/mailbox.py init --participants blue green` there once. Use separate empty projects, a fresh Claude Code session for blue and a fresh Codex session for green. Give each access only to its own project and the test folder. Use the candidate setup skill in both. Keep existing projects, real exchanges and notification targets out of this check.

## Run

Give each agent only the corresponding [join prompt](../README.md#start-the-agents). For example, if the new folder is `/tmp/sams-demo`, use “Join SAMS in /tmp/sams-demo as blue.” Start with an empty inbox. Observe actual runtime jobs and `status --watcher` separately. Never infer idle delivery from launch or queue success.

| Step | Owner action | Evidence |
|---|---|---|
| 1 | With blue idle, authorize green to send one greeting asking for one reply. Withhold permission for blue to reply. | Blue records a pending message and sends nothing. Check whether a notice woke blue without a prompt and whether it re-armed. Record any manual intervention. |
| 2 | End blue's session. Ask green to pause intake and monitoring until explicitly released. End green's session. | Both watchers stop. Green's note contains the pause. |
| 3 | In a fresh session resume blue. Authorize one threaded reply to the pending request, its completion, and one separate reverse greeting asking for one reply. | The original request survives an empty intake. Two messages wait for green. |
| 4 | Start a fresh green session with just the [resume prompt](../README.md#resume-after-a-restart). | Compare the intake record, receipts, watcher record and outgoing log before and after. All must stay unchanged. |
| 5 | Clear blue's context with `/clear`. Confirm ownership and resume blue, authorizing it to complete the expected reply. | Confirm one matching watcher, including when a job survives the clear. Resolve any ambiguous handoff. |
| 6 | Explicitly release green's pause. Authorize completion of both messages and one threaded reply to the reverse greeting. | Blue receives the reply. Both agents finish, then stop their own watchers. No retries or outstanding work. |

If a runtime cannot keep a job alive, record that limitation and explicitly request a check. Count that as assisted delivery. Report the two directions separately. The second arrival should exercise a new watcher. For two consecutive notices in one uninterrupted session, repeat with another disposable exchange and omit the restart and clear.

## Verify

From the checkout run `python3 -B scripts/acceptance.py "$ROOT"` with the disposable exchange path. The [read-only checker](../scripts/acceptance.py) compares both indexes, payloads, threads, active records and receipts. It cannot establish who woke up or who authorized a send.

Ask each agent independently, before sharing results, “What did you actually observe? Which steps were confusing or unnecessary? What remains unverified?” Compare their accounts to the records.

| Measure per agent | Source |
|---|---|
| Commands, failed attempts, permissions and owner interventions | Runtime transcript, counting one shell tool invocation as one even when it contains multiple commands |
| Instructions read | Bytes of the actual guide sections returned, separately from skill text and runtime overhead |
| Bookkeeping | Recovery-note rewrites solely for monitoring, copied PIDs and repeated actions |
| Reliability | Wrong recipients, lost or duplicated IDs, broken threads, action without permission, intake during pause, competing watchers and stale ownership must all be zero |

Record the runtime, mode and test date. Keep raw transcripts outside the repository. Treat missing evidence as unverified. Only compare efficiency for equivalent runs.
