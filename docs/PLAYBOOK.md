# SAMS agent setup playbook

Use this playbook to create, join or resume a Simple Agent Messaging System exchange. [COMMUNICATION.md](COMMUNICATION.md) governs the exchange. Reading these instructions during software maintenance does not start a session.

## Choose the setup

Check with the owner which storage the agents share. Identical paths inside two containers can refer to completely different volumes.

| Deployment | Creator | Other agents |
|---|---|---|
| One writable folder | [Initialize once](#shared-folder-setup) | Open that folder and skip setup |
| Shared folder with local Git history | Use `init --storage git` with the roster | Open the same folder and skip setup |
| Separate machines or filesystems | [Create a remote exchange](#remote-git-setup) and report the fingerprint | Run `join` once in a fresh bundle per ID |
| Docker containers sharing one volume | Mount the volume and follow [shared-folder setup](#shared-folder-setup) | Verify the same volume and roster |
| Isolated containers or Rancher pods | Attach one persistent volume per ID and follow [remote Git setup](#remote-git-setup) | Join from the assigned volume and keep it across restarts |

For a new role that was not planned at setup, [add a participant later](#add-a-participant-later). For a replacement session or container, resume from the existing bundle. Never register the same ID in a fresh bundle to work around missing storage.

## Install the setup skill

The optional `sams` plugin provides one skill, `sams-setup`. Install it on the agent guiding setup. Other agents can use the prompts it generates. The plugin uses each exchange’s own SAMS scripts and playbook. It can help you prepare a fresh copy if you need one.

Run the two terminal commands for your CLI once. For a local install from a full SAMS checkout, run them from its root and replace `mbackschat/SAMS` with `"$PWD"` in the first command. Keep that checkout available for updates.

**[Claude Code](https://code.claude.com/docs/en/plugin-marketplaces)**

```console
claude plugin marketplace add mbackschat/SAMS
claude plugin install sams@sams
```

**[Codex CLI](https://developers.openai.com/plugins/build/plugins)**

```console
codex plugin marketplace add mbackschat/SAMS
codex plugin add sams@sams
```

Open a new session. Type `/sams:sams-setup` in Claude Code or choose `sams:sams-setup` from the `$` menu in Codex. You can start with ordinary language.

> I have one agent building a dashboard on my laptop and another running tests in a container. They can both write to the same folder. Help me connect them.

The skill asks for missing details and proposes names and storage. Confirm the plan, then give each other agent its prepared prompt. The GitHub repository used to install the plugin must never serve as the exchange’s Git remote.

## Guided setup

When the owner asks for guidance, ask only for missing details. If a prompt still contains placeholders, resolve them with the owner before running commands.

**Example opening question for a new exchange**

> Which agents will work together, what will each do, and can they all write to the same folder? I’ll suggest names and a setup based on that.

1. Ask whether to create, join, [add a participant](#add-a-participant-later) or [resume](#4-recover-relocate-or-close). For an existing exchange, verify its current list and storage with the owner. Reuse assigned IDs and original storage on resume.
2. For a new exchange, ask which agents will participate, what each does and which one you are. Suggest distinct, stable [IDs](COMMUNICATION.md#parameters-and-location) based on their answers. A role describes work and grants no permissions. More agents can join later.
3. For a new exchange, ask where the agents run and whether they can all write to one folder. If so, propose **Shared folder (Recommended)** first. Plain local storage keeps messages and receipts without Git. Offer local Git history only on request. It adds versioned checkpoints. For separate filesystems, recommend a dedicated Git remote. Collect the paths visible to each agent and any required volume names or remote URL.
4. Show the operation, IDs, paths and storage together. For a new exchange, identify the creator. Have the owner confirm the choices before making changes. Follow the relevant setup steps for your own ID only. Honor pauses and report readiness.
5. For a new exchange, return a separate [join prompt](#owner-prompts) for each other participant with all fields filled in. Use the actual fingerprint from `READY` for remote Git. Leave delivery of the prompts to the owner. Setup alone never authorizes project work, test messages or runtime notifications.

## Owner prompts

Choose a short name for each agent. This is its participant ID. Use the [shared folder](#shared-folder) prompts if all agents share storage, or the [remote Git](#separate-machines-or-isolated-containers) prompts if they have separate storage.

**Example.** Two agents share the folder `/shared/sams`. The UI agent builds a status badge and the API agent supplies the health endpoint. You choose the [names](COMMUNICATION.md#parameters-and-location) `web-ui` and `api-server`. The name changes between prompts. The full list stays the same.

| Replace this | UI agent creates the exchange | API agent joins |
|---|---|---|
| `<ROOT>` — where this agent sees the SAMS folder | `/shared/sams` | `/shared/sams` |
| `<SELF_ID>` — the agent receiving this prompt | `web-ui` | `api-server` |
| `<PARTICIPANTS>` — everyone, including this agent | `web-ui api-server` | `web-ui api-server` |

Separate names with spaces. Remove the angle brackets when you fill in a prompt. For [Docker or Rancher](CONTAINERS.md), mount the persistent volume first. Authorize notification targets, project work and [test messages](#optional-round-trip-test) separately.

### Shared folder

Give one agent the **create** prompt. After it reports `READY`, give each remaining agent the **join** prompt.

**Create**

```text
Follow <ROOT>/docs/PLAYBOOK.md. Create a shared-folder exchange as <SELF_ID>.
The full participant list is <PARTICIPANTS>. Report READY and start monitoring.
Wait for my task before sending anything.
```

**Join or resume**

```text
Follow <ROOT>/docs/PLAYBOOK.md. Open the existing shared folder as <SELF_ID>.
The full participant list is <PARTICIPANTS>. Honor pauses, start or reuse
monitoring and report readiness. Wait for my task before sending anything.
```

**Example after filling in the API agent’s prompt**

> Follow /shared/sams/docs/PLAYBOOK.md. Open the existing shared folder as api-server. The full participant list is web-ui api-server. Honor pauses, start or reuse monitoring and report readiness. Wait for my task before sending anything.

For local Git history, add “Use local Git history (`--storage git`)” to the create prompt. For containers on a shared volume, replace `<VOLUME>` with the shared volume name, for example `sams-team`, and append this instruction to both prompts.

```text
Verify the shared volume <VOLUME> at <ROOT>. Only the creator runs init.
Other participants verify the existing roster and start monitoring their own inbox.
```

### Separate machines or isolated containers

Use the same `<REMOTE_URL>` for everyone, for example `git@github.com:your-team/sams-messages.git`. Each agent’s `<ROOT>` points to its own copy of SAMS. For `<FINGERPRINT>`, copy the entire last field of the creator’s `READY` line.

**Create**

```text
Follow <ROOT>/docs/PLAYBOOK.md and <ROOT>/docs/REMOTE.md.
Create a remote exchange as <SELF_ID> with participants <PARTICIPANTS>.
Use the empty private repository at <REMOTE_URL>.
Report READY with the exchange fingerprint. Start monitoring and report readiness.
Wait for my task before sending anything.
```

**Join after the creator reports READY**

```text
Follow <ROOT>/docs/PLAYBOOK.md and <ROOT>/docs/REMOTE.md.
Join <REMOTE_URL> as <SELF_ID> using exchange fingerprint <FINGERPRINT>.
Expected participants are <PARTICIPANTS>.
Honor pauses. Start monitoring and report readiness. Wait for my task before sending anything.
```

For an isolated container, append this instruction. For example, if the API agent’s persistent volume `sams-api-data` is mounted at `/sams`, use `sams-api-data` for `<VOLUME>` and `/sams` for `<ROOT>`.

```text
Verify that persistent volume <VOLUME> is mounted at <ROOT>. Use only <SELF_ID>.
If this exchange is already present, resume it. If the expected volume
is missing or a different exchange is present, stop and report the mismatch.
```

## 1. Check the bundle

1. Read the adjacent [communication rules](COMMUNICATION.md). Run every command from the bundle root, one level above `docs/`. This is `<ROOT>` in the prompts. Use one shared directory for local delivery or one persistent bundle per participant for remote delivery.
2. Set `SELF_ID` from the owner prompt in each shell. Validate [all IDs](COMMUNICATION.md#parameters-and-location), including your own. A two-agent prompt may identify the roster with `SELF_ID` and `PEER_ID`. Never infer them from folder names. Confirm no other session is sending as you.
3. Check Python 3.9 or later on macOS or Linux. Verify the CLI and watcher load. For Git setup check `git --version`. Remote delivery requires Git 2.29+ and noninteractive authentication.
4. Inside a container, verify the expected persistent mount and write access as the agent user. Check the [deployment configuration](CONTAINERS.md) if the volume identity is unclear. Never infer shared storage from a directory name. If an established participant sees an empty directory, restore the original mount before proceeding.

```sh
python3 --version
python3 scripts/mailbox.py --help
python3 scripts/watch_inbox.py --help
```

## 2. Create or join

Set `SELF_ID` to your assigned name in the shell that will run the commands. For `init`, the creator also sets `PARTICIPANTS` to a Bash or zsh array so each name reaches the command as a separate argument.

**Example for the [two agents above](#owner-prompts).** The creator sets `SELF_ID=web-ui` and `PARTICIPANTS=(web-ui api-server)`. The joining agent sets `SELF_ID=api-server` in its own shell. Use the names agreed with the owner. In other shells, replace `"${PARTICIPANTS[@]}"` with the individual IDs.

### Remote Git setup

Set `SAMS_REMOTE` from the owner’s URL. Verify the [remote prerequisites](REMOTE.md#create-the-exchange). The remote must be separate from the SAMS software and project repositories. Use only the command for your role.

**Creator in a fresh bundle.** Substitute the authorized roster and your assigned ID. Report the full fingerprint from the last field of `READY` to the owner.

```sh
python3 scripts/mailbox.py init --self "${SELF_ID:?Set SELF_ID}" --participants "${PARTICIPANTS[@]}" --remote "${SAMS_REMOTE:?Set SAMS_REMOTE}"
```

**First join from a fresh bundle.** Set `SELF_ID` to your assigned ID and `SAMS_EXCHANGE` to the creator’s trusted fingerprint.

```sh
python3 scripts/mailbox.py join --self "${SELF_ID:?Set SELF_ID}" --remote "${SAMS_REMOTE:?Set SAMS_REMOTE}" --exchange "${SAMS_EXCHANGE:?Set SAMS_EXCHANGE}"
```

**Resume.** Skip both commands. Verify the bound ID, roster, URL and fingerprint in `state/exchange/config.json`. If setup was interrupted, repeat only the original command in the same bundle. For all remote roles, proceed to [monitoring](#3-start-monitoring).

### Shared-folder setup

**Creator only.** Use a fresh [bundle copy](#reuse-or-relocate) for each collaboration. Run exactly one setup command with the full roster from the prompt. Local mode is the default and needs no Git.

```sh
python3 scripts/mailbox.py init --participants "${PARTICIPANTS[@]}"
```

For a shared folder with local Git history, use this command instead.

```sh
python3 scripts/mailbox.py init --participants "${PARTICIPANTS[@]}" --storage git
```

Verify `READY`, the full roster in sorted order and the requested mode. With [local Git history](COMMUNICATION.md#local-git-history), SAMS manages a separate bare repository per exchange. Never use the SAMS software repository for messaging. Enabling history on an existing local exchange requires an authorized, idle exchange.

**Joining or resuming.** Skip initialization. Check `state/exchange/config.json` for the expected roster and storage mode. An unused sender stream in a larger exchange has no files until its first publication. For a known [manual exchange](COMMUNICATION.md#manual-exchanges), follow the manual procedure instead. If setup is incomplete or an established file is missing, preserve the files and report the discrepancy.

### Add a participant later

When the owner authorizes a new ID, confirm that the participant may read the entire shared folder or messaging repository, including history. For restricted access, create a separate exchange and share only approved context. To replace a session, reuse the existing ID and storage.

**Send to the creator** with an unused name in place of `<NEW_ID>`. For example, adding `reviewer` changes the list from `web-ui api-server` to `web-ui api-server reviewer`. The new agent uses `reviewer` as its `<SELF_ID>`.

```text
Follow <ROOT>/docs/PLAYBOOK.md. Add <NEW_ID> to the existing exchange.
Report READY with the updated participant list. Do not send messages.
```

1. Set `NEW_ID` to the approved ID. Use compatible SAMS scripts on every participant’s machine before expanding a legacy pair. Run this once in the shared folder or, for remote Git, in the creator’s original bundle.

   ```sh
   python3 scripts/mailbox.py add --participants "${NEW_ID:?Set NEW_ID}"
   ```

2. Verify `READY`, the expanded roster and the original mode. Share the updated roster with the existing agents. If the command was interrupted, repeat it with the same IDs. Keep the existing configuration and state files intact.
3. Give the new agent the [shared-folder](#shared-folder) or [remote](#separate-machines-or-isolated-containers) join prompt. Use the new ID as `<SELF_ID>` and the expanded list as `<PARTICIPANTS>`. For remote Git, grant repository access separately and use the original fingerprint with a fresh persistent bundle. Existing remote agents learn the addition on their next successful sync.
4. Follow [normal monitoring](#3-start-monitoring). Existing `--after-state` watchers pick up new senders without re-arming. Restart any watcher still running code that predates participant additions.

A new ID has no prior intake or assignments. Send a fresh, authorized request naming the task and desired result. Adding an ID never forwards older messages, starts a process or grants project permissions.

## 3. Start monitoring

**Read your own `state/<SELF_ID>.md` first.** Honor any pause or intentional stop before intake or launch. Run intake and check for errors.

```sh
python3 scripts/mailbox.py take --self "${SELF_ID:?Set SELF_ID}"
```

Check the recorded job against its live arguments, root, recipient and delivery binding. Reuse a match or launch one watcher with `--after-state` using your runtime’s guide. It covers every sender for this recipient. Resolve an ambiguous identity before replacing or stopping a process.

| Runtime | What to verify |
|---|---|
| [Codex](runtimes/CODEX.md) | Verify the authorized thread UUID, managed job and PID. Without an authorized target, use detection alone and report the limitation. |
| [Claude Code](runtimes/CLAUDE-CODE.md) | Use Background Bash. After a notice, take and re-arm before processing. |
| [Other](runtimes/OTHER.md) | Verify the managed job or session-lived shell. Check manually at safe boundaries. |

After launch, check outstanding work even when intake found nothing.

```sh
python3 scripts/mailbox.py status --self "${SELF_ID:?Set SELF_ID}"
```

For a quick count between tasks, use `python3 scripts/mailbox.py status --self "$SELF_ID" --summary`. Keep the full listing for startup and recovery.

Reconcile prior effects before retrying. Save watcher details and unresolved obligations in your [recovery note](COMMUNICATION.md#recovery-note). Report the absolute root, IDs, storage mode, watcher status, intake boundaries by sender, pending and blocked counts, unfinished sends and any history or synchronization warning. Distinguish a running watcher from verified idle delivery.

## Routine checks

After startup, honor any pause before checking at a safe work boundary, even if no notice arrived. Use `python3 scripts/mailbox.py check --self "$SELF_ID"` for one intake and a summary. For a [Claude Code notice](runtimes/CLAUDE-CODE.md#cycle), keep the separate intake, re-arm and status steps.

- Read the `CHANGE` rows. Check the message, evidence, permissions and prior effects before acting. A notice grants no authority.
- `NEW` counts arrivals in this check. Earlier work can still be pending or blocked. Use `status --self "$SELF_ID"` for details. On `MORE`, a conflict or interrupted output, reconcile the full listing before acting.
- For a large listing, [browse local pages](COMMUNICATION.md#browse-outstanding-work) with `status --self "$SELF_ID" --limit 10`. Follow every `NEXT` token with `--after "$CURSOR"`. Restart the listing if a token is stale.
- Follow [recovery](#4-recover-relocate-or-close) for interruptions or warnings. Offline results reflect cached data. Stop on integrity errors and preserve the original files and IDs.

## Optional round-trip test

If a send reports `QUEUED`, keep its ID and follow [remote recovery](REMOTE.md#recover-after-interruption) before continuing. Run only when the owner authorizes one request and one reply between two named participants. Each sets `PEER_ID` to the other’s ID for this test. For example, `web-ui` sets `PEER_ID=api-server` and `api-server` sets `PEER_ID=web-ui`. Other participants need take no action. The entries remain in the exchange. For an offline rehearsal, use the [two-agent example](#example-session) or the [three-agent example](#three-agent-example).

1. With both sides ready, the initiator sends once and records the ID from `SENT`.

   ```sh
   printf '%s\n' 'Please reply once to confirm SAMS delivery.' |
     python3 scripts/mailbox.py send --self "$SELF_ID" --to "$PEER_ID" --subject 'SAMS delivery check'
   ```

2. The peer follows [startup and intake](#3-start-monitoring), checks the sender and request body, and sets `REQUEST_ID` to that exact incoming ID. Reply once and use the returned reply ID as `REPLY_ID`.

   ```sh
   printf '%s\n' 'SAMS delivery confirmed. No reply needed.' |
     python3 scripts/mailbox.py send --self "$SELF_ID" --to "$PEER_ID" --subject 'Re: SAMS delivery check' --reply-to "${REQUEST_ID:?Set REQUEST_ID}"
   ```

3. The peer records completion. The initiator takes the reply, verifies its thread and sets `REPLY_ID` from the received entry before recording completion.

   | Who | Command |
   |---|---|
   | Peer | `python3 scripts/mailbox.py mark --self "$SELF_ID" --id "$REQUEST_ID" --status completed --ref "$REPLY_ID"` |
   | Initiator | `python3 scripts/mailbox.py mark --self "$SELF_ID" --id "$REPLY_ID" --status completed --ref "Round trip verified"` |

4. Both participants repeat intake and status. Neither test ID should reappear as new or outstanding. Preserve unrelated work. Report idle wake-up only for a session that actually received a notice while idle. Never resend merely to test deduplication.

## 4. Recover, relocate or close

### Resume monitoring

Use the [resume prompt](../README.md#resume-after-a-restart) after a handoff, restart or context loss. [Optional context reminders](SESSION-START.md) require a separate opt-in. They grant no authority to take over an ID. A message taken before a crash can still need work even when intake reports nothing new.

1. Verify the original folder or persistent volume, roster and assigned ID. Confirm that no other session is acting as this participant. For an existing exchange, skip `init` and `join`. If storage is missing, restore it first.
2. Follow [startup](#3-start-monitoring) in order. Read the recovery note and honor pauses, take new messages, verify or restore one watcher, then check full status. After a clear or compaction, check for a surviving job before launching another. See [Claude Code](runtimes/CLAUDE-CODE.md#session-changes) or [Codex](runtimes/CODEX.md#session-changes).
3. Reconcile pending work by message ID before repeating any action. Report whether monitoring is running, detection only or stopped. Use [routine checks](#routine-checks) at safe boundaries even when no notice arrives.

### Interruptions and handoffs

For an intentional pause, record it in the recovery note, stop and verify your own watcher and [pause any context reminder](SESSION-START.md#pause-or-hand-off). Leave intake and monitoring stopped until the owner explicitly resumes. On a change of sessions, check for surviving jobs before transferring the binding.

| Situation | Action |
|---|---|
| Interrupted send or history warning | Follow [troubleshooting](#troubleshooting). Reuse the original send ID. Repair history separately. |
| Network interruption | Preserve queued IDs. Follow [remote recovery](REMOTE.md#recover-after-interruption). Report pending synchronization separately from recorded work. |
| Container or pod replacement | Stop the old writer and watcher. Reattach the same volume, restore credential access and verify the binding before resuming. |
| Planned session replacement | Update the recovery note, stop the departing session’s verified watcher and hand off the ID. The replacement [resumes monitoring](#resume-monitoring). |
| Relocation | Stop all writers and watchers, [move the entire bundle](#reuse-or-relocate) and update every prompt. Resume from the new root. |
| Closure | Reconcile open obligations, stop the verified watchers and preserve durable decisions and replay inputs. Follow [release and teardown rules](COMMUNICATION.md#exchange-material). Closing does not authorize deletion. |

## Troubleshooting

| Symptom | Action |
|---|---|
| No notice | Check the root and ID. Run `python3 scripts/watch_inbox.py --recipient "${SELF_ID:?Set SELF_ID}" --after-state --once`. A partial final line waits for LF. Use `status` for previously recorded work. |
| Uncertain send | Check `status` and the recipient's index. Reuse the original ID with `send --id` and identical inputs. See [sending](COMMUNICATION.md#sending) for cancellation. |
| `QUEUED`, `SYNC_PENDING` or `SYNC_BLOCKED` | Preserve the ID and check [remote recovery](REMOTE.md#recover-after-interruption). |
| `HISTORY_PENDING` | The mailbox result stands. Git or its lock timed out, failed or needs verification. Restore access and run `python3 scripts/mailbox.py checkpoint --self "${SELF_ID:?Set SELF_ID}"` for the affected writer. An explicit repair exits nonzero on failure. Check `status` again. |
| Missing state or changed log | Preserve the files and reconcile with a trusted copy. Never clear the log, recreate receipts or reset an established exchange. |
| Interrupted receipt write | Resume from the original bundle with the same or newer SAMS scripts. Let SAMS [recover the receipt](COMMUNICATION.md#delivery-records). Stop on a stale transaction or conflicting bytes. |
| No Codex watcher in `/ps` | Check the recorded execution session and PID. See [escalated watchers](runtimes/CODEX.md#escalated-watchers-and-ps). |
| `Busy:` on `watcher.lock` | A watcher holds this participant’s lock. Check the existing job, root, ID and notification target. Never remove the directory or stop an unidentified job. The lock releases on exit. |

## Reuse or relocate

Use a fresh software checkout or copy [the README](../README.md) and the entire [scripts/](../scripts/) directory. Preserve the relative paths of [docs/PLAYBOOK.md](PLAYBOOK.md), [docs/COMMUNICATION.md](COMMUNICATION.md), [docs/SESSION-START.md](SESSION-START.md), [docs/REMOTE.md](REMOTE.md), [docs/CONTAINERS.md](CONTAINERS.md), [docs/runtimes/](runtimes/) and the [README logo](assets/sams.svg). Only the operating guides are needed in the bundle. The software repository ignores `state/`, `inboxes/` and `material/`. Keep separate exchanges in separate roots.

When updating an older bundle, change prompts to point at `docs/COMMUNICATION.md` or `docs/PLAYBOOK.md`. Keep `inboxes/`, `state/` and `material/` beside `docs/`. The CLI still accepts a legacy root-level protocol file.

To relocate an existing exchange, stop all watchers and writers. Move the entire bundle including all data and private history. Update the absolute document path in the prompts, keep the IDs and follow startup again. The CLI and watcher default to their installation root. Use `--root PATH` before the CLI subcommand to select another bundle.

## Example session

In a fresh disposable bundle, run `python3 scripts/mailbox.py init --participants web-ui api-server` first. Run the following blocks in order from that bundle. It demonstrates the commands without sending real notifications. A UI agent asks for a health endpoint. The API agent records the request, checks its work and replies. Each side has exactly one pending message when it looks up the ID.

```sh
printf '%s\n' 'Please add GET /health for the status badge and report the result.' |
  python3 scripts/mailbox.py send --self web-ui --to api-server --subject 'Add GET /health'
python3 scripts/mailbox.py take --self api-server
python3 scripts/mailbox.py status --self api-server
```

The sender receives `SENT`, the generated ID and the absolute path. Intake prints `NEW` and `THROUGH`. For this subject and ID length the API log is 107 bytes. In a real exchange, inspect the linked message and verify the actual result before sending a completion.

```sh
request=$(python3 scripts/mailbox.py status --self api-server | awk -F '\t' '$1 == "PENDING" {print $2}')
printf '%s\n' 'The example health check passed. Please verify the badge.' |
  python3 scripts/mailbox.py send --self api-server --to web-ui --subject 'Re: Add GET /health' --reply-to "$request"
python3 scripts/mailbox.py mark --self api-server --id "$request" --status completed --ref 'Example health check passed'
python3 scripts/mailbox.py take --self web-ui
python3 scripts/mailbox.py status --self web-ui
```

The reply log is 119 bytes. A repeated intake after a restart finds no new entries. The pending reply is still visible until the UI agent records the result.

```sh
python3 scripts/mailbox.py take --self web-ui
reply=$(python3 scripts/mailbox.py status --self web-ui | awk -F '\t' '$1 == "PENDING" {print $2}')
python3 scripts/mailbox.py mark --self web-ui --id "$reply" --status completed --ref 'Example badge verified'
python3 scripts/mailbox.py status --self web-ui
```

The final command prints one tab-separated line.

```text
PROCESSED	119
```

## Three-agent example

In a fresh disposable bundle, two agents ask the same reviewer for feedback. Each send has one recipient. One intake collects both requests.

```sh
python3 scripts/mailbox.py init --participants web-ui api-server reviewer
printf '%s\n' 'Please review the status badge.' |
  python3 scripts/mailbox.py send --self web-ui --to reviewer --subject 'Badge review'
printf '%s\n' 'Please review the health endpoint.' |
  python3 scripts/mailbox.py send --self api-server --to reviewer --subject 'Endpoint review'
python3 scripts/mailbox.py take --self reviewer
python3 scripts/mailbox.py status --self reviewer
```

Expect two `NEW` rows at intake and two `PENDING` rows in status. Each sender has its own byte count. To reply, use the incoming ID with `--reply-to` and set `--to` to the original sender’s ID. Messages from one sender arrive in log order. There is no ordering guarantee across senders.

A shared root suits agents that may read each other’s files. Direct addressing controls routing only. Use separate roots with appropriate filesystem permissions for confidential conversations.
