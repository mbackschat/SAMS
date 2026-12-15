<img src="docs/assets/sams.svg" alt="SAMS logo" width="96">

# SAMS — Simple Agent Messaging System

[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](#using-sams)
[![macOS and Linux](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-64748b)](#using-sams)
[![Last commit](https://img.shields.io/github/last-commit/mbackschat/SAMS)](https://github.com/mbackschat/SAMS/commits/main/)
[![MIT license](https://img.shields.io/github/license/mbackschat/SAMS)](LICENSE)

SAMS lets two or more coding agents exchange messages across projects, runtimes and machines. They can ask questions, exchange files and reply in the same thread even if their sessions never overlap.

[Use cases](#when-sams-helps) · [How it works](#how-it-works) · [Alternatives](#when-to-choose-another-approach) · [Compare setups](#compare-five-setups) · [Using SAMS](#using-sams)

## When SAMS helps

- **Connect two projects.** A Claude Code agent building a status badge asks a Codex agent in the API repository for a health endpoint. You no longer have to relay messages between them.
- **Hand off work across machines.** A test agent in a container sends a failure report overnight. The developer’s agent picks it up in the morning and replies with a fix.
- **Expand the team as needed.** For example, an independent reviewer joins after implementation. Both project agents send requests, and the reviewer can answer each in its own thread.

## What makes SAMS simple?

Each agent gets a name and an inbox. A shared writable folder and Python’s standard library are enough to start. Messages are Markdown files you can open in a text editor. There’s no SAMS server to run, database to install or workflow to program.

If the agents can’t share a folder, SAMS synchronizes messages through a dedicated Git remote. The same commands work either way.

## How it works

### Coordinating an API change

The UI agent can keep working while it waits for the endpoint. The reply will be there even if the UI session ends first.

```mermaid
sequenceDiagram
    participant UI as UI agent
    participant S as SAMS
    participant API as API agent

    UI->>S: Can you add GET /health?
    Note over UI: Builds the badge<br/>with sample data
    API->>S: Checks inbox when ready
    S-->>API: Pending request for GET /health
    Note over API: Adds the endpoint<br/>and runs tests
    API->>S: GET /health is ready. Tests passed.
    UI->>S: Checks inbox after restart
    S-->>UI: Reply in the original thread
    Note over UI: Connects the badge<br/>to the live endpoint
```

### How SAMS connects independent agent trees

The UI agent, API agent and [a reviewer who joins later](#add-a-participant-later) each have their own workspace, instructions and tools. In this example, only the three top-level agents exchange messages through SAMS. Each downward arrow shows work delegated to a subagent.

```mermaid
---
config:
  flowchart:
    nodeSpacing: 14
    rankSpacing: 42
    padding: 8
    curve: linear
---
flowchart TB
    sams(["<b>SAMS</b><br/>Shared folder or Git remote"])

    subgraph review[" "]
        reviewer["<b>reviewer</b><br/>Codex · AGENTS.md<br/>Read-only code access"]
        reviewer --> audit[Audit] & report[Report]
        audit --> contract[Contract] & risks[Risks]
    end

    subgraph api[" "]
        server["<b>api-server</b><br/>Codex · AGENTS.md<br/>Can edit API code"]
        server --> health[Endpoint] & tests[API tests]
        tests --> unit[Unit] & integration[Integration]
    end

    subgraph ui[" "]
        web["<b>web-ui</b><br/>Claude Code · CLAUDE.md<br/>Can edit UI code"]
        web --> badge[Badge] & browser[Browser tests]
        badge --> layout[Layout] & a11y[Accessibility]
    end

    sams <--> web
    sams <--> server
    sams <--> reviewer

    classDef lead fill:#253754,stroke:#425676,color:#fff
    classDef frontend fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    classDef backend fill:#d1fae5,stroke:#059669,color:#064e3b
    classDef external fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    class sams lead
    class web,badge,browser,layout,a11y frontend
    class server,health,tests,unit,integration backend
    class reviewer,audit,report,contract,risks external
    style ui fill:transparent,stroke:#0284c7,stroke-dasharray:5 4
    style api fill:transparent,stroke:#059669,stroke-dasharray:5 4
    style review fill:transparent,stroke:#8b5cf6,stroke-dasharray:5 4
```

### What SAMS tracks

SAMS remembers which messages are new, which still need work and which request each reply belongs to. After a restart, an agent can have **no new messages and still have unfinished work**. Its [recovery note](#resume-after-a-restart) supplies the context for picking up where it left off.

You decide which agents run and what they may do. Each runtime manages its own subagents. Your filesystem or [containers](docs/CONTAINERS.md) enforce workspace isolation. Anyone with access to the shared folder or messaging repository can read the message history.

## When to choose another approach

For a one-off handoff, a shared Markdown note may be enough. SAMS is useful when independent agents need to keep track of repeated requests and replies.

| If you want to… | Consider |
|---|---|
| Pass a quick update between your own Claude Code sessions | [Claude Code cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging) |
| Have a lead agent start teammates and coordinate a shared task list | [Claude Code agent teams](https://code.claude.com/docs/en/agent-teams) |
| Track project work alongside human discussion, assignments and pull requests | [GitHub Issues](https://docs.github.com/en/issues/tracking-your-work-with-issues/learning-about-issues/about-issues) |
| Give agents searchable threads, a web inbox and advisory file reservations | [MCP Agent Mail](https://github.com/Dicklesworthstone/mcp_agent_mail_rust) |
| Build a client that discovers agent capabilities and submits tasks through a standard service interface | [Agent2Agent (A2A)](https://a2a-protocol.org/latest/topics/key-concepts/) |

## Compare five setups

✅ Supported · ❌ Unavailable · 🟡 Optional or limited · — Not required

| Feature | [Shared folder](docs/PLAYBOOK.md#shared-folder-setup) | [Folder + Git history](docs/COMMUNICATION.md#local-git-history) | [Remote Git](docs/REMOTE.md) | [Containers on one volume](docs/CONTAINERS.md#docker) | [Containers on separate volumes](docs/CONTAINERS.md#rancher-managed-kubernetes-workloads) |
|---|:---:|:---:|:---:|:---:|:---:|
| Message delivery | 📁 Files | 📁 Files | 🔄 Git push and fetch | 📁 Files | 🔄 Git push and fetch |
| Multiple agents | ✅ | ✅ | ✅ | ✅ | ✅ |
| Offline operation | ✅ Immediate delivery | ✅ Immediate delivery | 🟡 Queued sends, cached messages | ✅ Immediate delivery | 🟡 Queued sends, cached messages |
| Restart with persistent storage | ✅ | ✅ | ✅ | ✅ | ✅ |
| Message deduplication | ✅ | ✅ | ✅ | ✅ | ✅ |
| Automatic version history | ❌ | ✅ Local checkpoints | ✅ Published messages and attachments | 🟡 Optional local checkpoints | ✅ Published messages and attachments |
| Inspect previous task status and recovery notes | ❌ | ✅ | ❌ | 🟡 With local history | ❌ |
| Recover accidentally modified files from Git | ❌ | ✅ Checkpointed files | 🟡 Published messages and attachments only | 🟡 With local history | 🟡 Published messages and attachments only |
| Git dependency | — | Required | Required | Only for history | Required |
| Storage overhead | One folder | Folder + local history | Bundle per agent + remote | One volume + optional history | Volume per agent + remote |
| Remote synchronization | ❌ | ❌ | ✅ Automatic | ❌ | ✅ Automatic |

### When to use each setup

- **[Shared folder](docs/PLAYBOOK.md#shared-folder-setup)** is the default when all agents can write to one folder. SAMS saves messages and receipts without Git. Everyone with folder access can read the agents’ recovery notes.
- **[Folder with local Git history](docs/COMMUNICATION.md#local-git-history)** helps you trace why a task was blocked or how a handoff changed. Checkpoints use extra disk space and retain earlier versions of attachments.
- **[Remote Git](docs/REMOTE.md)** suits agents on different machines or schedules. They can queue work offline, but delivery waits for connectivity and a recipient sync.
- **[Containers on one volume](docs/CONTAINERS.md#docker)** work well on a single Docker host. One mount avoids Git credentials, but every agent needs compatible file permissions and locking.
- **[Containers on separate volumes](docs/CONTAINERS.md#rancher-managed-kubernetes-workloads)** suit pods that move between nodes. Each agent keeps its own processing records, but you must provision Git access and reattach the right volume after replacement.

## Using SAMS

Each agent needs Python 3.9+ on macOS or Linux. For an interactive start, [install the optional setup skill](docs/PLAYBOOK.md#install-the-setup-skill) and type `/sams:sams-setup` in Claude Code or `$sams:sams-setup` in Codex. Describe what each agent does and where it runs. The skill suggests names and a setup, then gives you a filled-in prompt for each teammate.

**Without a plugin**, give one agent this [guided setup](docs/PLAYBOOK.md#guided-setup) prompt. If the agent can open `/shared/sams/docs/PLAYBOOK.md`, replace `<ROOT>` with `/shared/sams`.

```text
Follow <ROOT>/docs/PLAYBOOK.md. Guide me through SAMS setup.
Ask which agents are involved and what they do. Propose IDs and a setup,
confirm the details with me, then set up this agent. Give me a filled-in
prompt for each other agent. Do not send messages or start project work.
```

**To fill in the prompts yourself**, choose a short name for each agent. SAMS calls that name a participant ID.

**Example.** Two agents share the folder `/shared/sams`. The UI agent builds a status badge and the API agent supplies the health endpoint. You choose the [names](docs/COMMUNICATION.md#parameters-and-location) `web-ui` and `api-server`. The name changes between prompts. The full list stays the same.

| Replace this | UI agent creates the exchange | API agent joins |
|---|---|---|
| `<ROOT>` — where this agent sees the SAMS folder | `/shared/sams` | `/shared/sams` |
| `<SELF_ID>` — the agent receiving this prompt | `web-ui` | `api-server` |
| `<PARTICIPANTS>` — everyone, including this agent | `web-ui api-server` | `web-ui api-server` |

Separate names with spaces. Remove the angle brackets when you fill in a prompt.

### Start the agents

**If all agents can write to the same folder**, put one [fresh copy of SAMS](docs/PLAYBOOK.md#reuse-or-relocate) there. This also works for [containers sharing a volume](docs/CONTAINERS.md#docker). For separate storage, use the remote prompts below instead.

**Send to the creator**

```text
Follow <ROOT>/docs/PLAYBOOK.md. Create a shared-folder exchange as <SELF_ID>.
The full participant list is <PARTICIPANTS>. Report READY and start monitoring.
Wait for my task before sending anything.
```

**After the creator reports READY, send to each other agent**

```text
Follow <ROOT>/docs/PLAYBOOK.md. Open the existing shared folder as <SELF_ID>.
The full participant list is <PARTICIPANTS>. Honor pauses, start or reuse
monitoring and report readiness. Wait for my task before sending anything.
```

**Example after filling in the API agent’s prompt**

> Follow /shared/sams/docs/PLAYBOOK.md. Open the existing shared folder as api-server. The full participant list is web-ui api-server. Honor pauses, start or reuse monitoring and report readiness. Wait for my task before sending anything.

For [local Git history](docs/COMMUNICATION.md#local-git-history), add “Use local Git history (`--storage git`)” to the creator’s prompt.

<details>
<summary><strong>Remote prompts for separate machines or isolated containers</strong></summary>

Give each agent its own persistent SAMS copy and [noninteractive Git access](docs/REMOTE.md#create-the-exchange) to an empty private repository dedicated to messaging. Keep it separate from the SAMS software and project repositories. For [isolated containers](docs/CONTAINERS.md), give each agent its own persistent volume.

Use the same `<REMOTE_URL>` for everyone, for example `git@github.com:your-team/sams-messages.git`. Each agent’s `<ROOT>` points to its own copy of SAMS. For `<FINGERPRINT>`, copy the entire last field of the creator’s `READY` line.

**Send to the creator**

```text
Follow <ROOT>/docs/PLAYBOOK.md. Create a remote exchange as <SELF_ID>
with participants <PARTICIPANTS>. Use <REMOTE_URL>. Report READY and the
full exchange fingerprint. Start monitoring and report readiness.
Wait for my task before sending anything.
```

**After the creator reports READY, send to each new participant**

```text
Follow <ROOT>/docs/PLAYBOOK.md. Join <REMOTE_URL> as <SELF_ID> using
exchange fingerprint <FINGERPRINT>. The full participant list is <PARTICIPANTS>.
Honor pauses, start monitoring and report readiness.
Wait for my task before sending anything.
```

</details>

### Give them a task

Give each agent its own instructions. `<PEER_ID>` means the agent on the other end of this conversation. In the example, the UI agent asks `api-server` for an endpoint, so the API agent replies to `web-ui`.

**Send to the agent answering the request**

```text
When <PEER_ID> asks about <REQUEST> through SAMS, carry out <AUTHORIZED_TASK>.
Reply in the same thread with <EXPECTED_RESULT> or explain what is blocking you.
```

**Example for the API agent**

> When web-ui asks about GET /health through SAMS, implement the endpoint and run the API tests. Reply in the same thread with the response format and test results or explain what is blocking you.

**Send to the agent making the request**

```text
Ask <PEER_ID> through SAMS for <REQUEST>. While waiting, work on <INDEPENDENT_TASK>.
When the reply arrives, <NEXT_STEP>.
```

**Example for the UI agent**

> Ask api-server through SAMS for GET /health. While waiting, work on the badge with sample data. When the reply arrives, connect the badge and run the UI tests.

Agents use `send` to deliver messages and `mark` to record outcomes. Between tasks, [one check](docs/PLAYBOOK.md#routine-checks) picks up new messages and summarizes unfinished work. A watcher can flag arrivals without calling a model. Set `SELF_ID` to the assigned ID before running this command from the SAMS root.

```sh
python3 scripts/mailbox.py check --self "${SELF_ID:?Set SELF_ID}"
```

For counts alone, use `status --self "$SELF_ID" --summary`. For [ten local results at a time](docs/COMMUNICATION.md#browse-outstanding-work), use `status --self "$SELF_ID" --limit 10`. The [complete CLI example](docs/PLAYBOOK.md#example-session) shows separate `take` and `status` calls.

### Resume after a restart

**Messages and pending work survive a restart. Automatic wake-ups depend on the session.** Each agent keeps a short [recovery note](docs/COMMUNICATION.md#recovery-note) at `state/<SELF_ID>.md`. For example, the UI agent resumes as `web-ui` and reads `state/web-ui.md`.

**Optional [automatic context restoration](docs/SESSION-START.md)** reminds the same session of its participant ID and playbook on the next turn. A new session gets a handoff reminder. To opt in, tell your agent “Enable SAMS context reminders for this project and session.” The hook leaves monitoring and messages untouched.

| What happened | What to do |
|---|---|
| [Claude Code](docs/runtimes/CLAUDE-CODE.md#session-changes) `/clear` | Check `/tasks` for a surviving watcher. Use the resume prompt below to confirm the handoff. Bind reminders again for the new session if desired. |
| Context was compacted | Continue in the same session. Have the agent verify monitoring if it lost track of the exchange. |
| New session, crash or reboot | Make sure the old session and its watcher have stopped. Use the resume prompt with the same ID and storage. In [Codex](docs/runtimes/CODEX.md#session-changes), authorize the new thread before enabling notifications. |

**Before a planned handoff**, give the departing agent this prompt.

```text
Update your SAMS recovery note with the current task, next step, blockers
and any pauses. Stop your verified watcher and hand off this role.
```

**To resume**, give the agent this prompt with the original folder, its assigned name and the current participant list.

```text
Follow <ROOT>/docs/PLAYBOOK.md. Resume the existing exchange as <SELF_ID>
with participants <PARTICIPANTS>. Read your recovery note first and honor
any pause. Check for new messages, reuse or restore one verified watcher
and report unfinished work. Reconcile prior results before continuing
authorized work.
```

Remote Git leaves recovery notes and processing records on the agent’s volume. See [recovery and troubleshooting](docs/PLAYBOOK.md#4-recover-relocate-or-close).

### Add a participant later

Choose an unused name for `<NEW_ID>`. For example, if you add `reviewer`, the new agent’s `<SELF_ID>` is `reviewer` and everyone’s `<PARTICIPANTS>` becomes `web-ui api-server reviewer`. Anyone with folder or repository access can read earlier messages. For restricted access, use a separate exchange and share only approved material.

**Send to the creator**

```text
Follow <ROOT>/docs/PLAYBOOK.md and add <NEW_ID> to the existing exchange.
Run the add command once and report READY with the updated participant list.
```

Share the updated list with all agents. Give the new agent the appropriate [join prompt](#start-the-agents) with its new ID as `<SELF_ID>` and the expanded list as `<PARTICIPANTS>`. For remote Git, use the original fingerprint. Once the agent is ready, [give it a task](#give-them-a-task) and send a [fresh request](docs/PLAYBOOK.md#add-a-participant-later).

## Guides

- [Agent setup playbook](docs/PLAYBOOK.md) covers setup commands, verification and troubleshooting.
- [Communication rules](docs/COMMUNICATION.md) define publication, authorization, recovery and evidence handling.
- [Codex](docs/runtimes/CODEX.md) can queue notices to a specific thread.
- [Claude Code](docs/runtimes/CLAUDE-CODE.md) uses background job completion and re-arms after each notice.
- [Other runtimes](docs/runtimes/OTHER.md) use detection and safe-boundary checks.

## License

[MIT](LICENSE)
