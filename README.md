<img src="docs/assets/sams.svg" alt="SAMS logo" width="96">

# SAMS — Simple Agent Messaging System

[![SAMS v1.24.0](https://img.shields.io/badge/SAMS-v1.24.0-167C66)](https://github.com/mbackschat/SAMS/releases/tag/v1.24.0)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](#install-on-a-new-machine)
[![macOS and Linux](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-64748b)](#install-on-a-new-machine)
[![Last commit](https://img.shields.io/github/last-commit/mbackschat/SAMS)](https://github.com/mbackschat/SAMS/commits/main/)
[![MIT license](https://img.shields.io/github/license/mbackschat/SAMS)](LICENSE)

SAMS lets two or more coding agents exchange messages across projects, runtimes and machines. They can ask questions, exchange files and reply in the same thread even if their sessions never overlap.

**[Install on a new machine](#install-on-a-new-machine)** · **[Start or join](#start-the-agents)** · **[OneDrive or ownCloud](docs/SYNC.md)** · **[Resume](#resume-after-a-restart)** · **[Agent playbook](docs/PLAYBOOK.md)**

[Supported CLIs](#supported-coding-agents) · [How it works](#how-it-works) · [Folder layout](#folder-layout) · [Architecture](docs/ARCHITECTURE.md) · [Alternatives](#when-to-choose-another-approach) · [Compare setups](#compare-setups)

## When SAMS helps

- **Connect two or more projects.** A Claude Code agent building a status badge asks a Codex agent in the API repository for a health endpoint.
- **Hand off work across machines.** A test agent in a container sends a failure report overnight. The developer’s agent picks it up in the morning and replies with a fix.
- **Expand the team as needed.** For example, an independent reviewer joins after implementation. Both project agents send requests, and the reviewer can answer each in its own thread.

The cookbook shows how to [align two development machines](https://github.com/mbackschat/SAMS/blob/main/docs/COOKBOOK.md#align-two-development-machines), [run an independent code review](https://github.com/mbackschat/SAMS/blob/main/docs/COOKBOOK.md#run-an-independent-code-review) and [bring in fresh readers](https://github.com/mbackschat/SAMS/blob/main/docs/COOKBOOK.md#bring-in-fresh-readers).

## Install on a new machine

Use macOS or Linux with Python 3.9+ available as `python3` on the agent’s `PATH`. All conversations share it. The commands below use Git. A plain shared folder needs only Python once the SAMS files are in place.

Upgrading Python in place needs no agent restart while a compatible `python3` stays on `PATH`. If you change where your shell finds Python, see [Python recovery](docs/PLAYBOOK.md#python-recovery).

For notices during a busy Codex CLI turn, the plugin includes a [reviewed WebSocket client](https://github.com/mbackschat/SAMS/blob/main/plugins/sams/vendor/README.md) for the local Codex daemon. If the first `python3` is too old, SAMS [looks for Python 3.11+](docs/runtimes/CODEX.md#active-turns) later on `PATH`. Without a compatible client, notices wait until idle.

One optional [`sams-setup` skill](docs/PLAYBOOK.md#install-the-setup-skill) handles setup, messages, monitoring, [named conversations](docs/SESSION-START.md#several-conversations-in-one-session) and [permissions](#remember-permission-after-clear). The creator can choose a [**Review**, **Collaboration** or **Integration** template](docs/PLAYBOOK.md#role-templates). Invitees can use the invitation without a plugin.

**Codex and Claude Code** start monitoring by default when you create or join. **Pi, OpenCode and T3 Code** need an [optional integration](#monitor-incoming-messages) for automatic wake-up in a shared folder. [Setup](docs/PLAYBOOK.md#setup-with-the-skill) checks access, reuses verified software and asks before downloading missing files.

**Already installed?** You can [update the skill](#update-the-setup-skill) and [update a conversation](#update-an-existing-conversation) separately. For [OneDrive or ownCloud](docs/SYNC.md), each agent needs read/write access to its local SAMS folder and the dedicated synced folder.

**Codex permissions.** When you choose storage, the agent explains any special access. Use [`/permissions`](docs/runtimes/CODEX.md#minimum-access) to review approvals. If an external folder needs write access, [start a fresh session](docs/runtimes/CODEX.md#start-with-folder-access) with `--sandbox workspace-write` and `--add-dir`. Keep these flags in the terminal command. The chat prompt stays the same.

For permission problems, [check access](docs/PLAYBOOK.md#access). For unexpected files, damaged records or watcher ownership, ask for a [read-only audit](docs/PLAYBOOK.md#check-a-conversation) (`doctor --audit`).

> Audit SAMS in ~/sams-sync-peer as peer. Report the first problem and how to fix it. Leave everything unchanged.

Install once for your CLI, then open a fresh session. Codex and Claude Code manage their own plugin caches.

**Codex CLI**

```sh
codex plugin marketplace add mbackschat/SAMS &&
codex plugin add sams@sams
```

**Claude Code**

```sh
claude plugin marketplace add mbackschat/SAMS &&
claude plugin install sams@sams
```

**Pi, OpenCode and GitHub Copilot CLI** · [One shared installation](docs/PLAYBOOK.md#portable-skill)

```sh
git clone https://github.com/mbackschat/SAMS.git SAMS &&
  python3 SAMS/scripts/install_skill.py --user
```

Keep that checkout in place. The installer links the skill into `~/.agents/skills/`. If you also use the Codex plugin, see [project-specific installation](docs/PLAYBOOK.md#portable-skill) to avoid duplicates.

**T3 Code** · [Join with the playbook](docs/PLAYBOOK.md#t3-code) or use the skill if the agent in your thread offers it. For wake-up, use the [experimental MCP bridge](https://github.com/mbackschat/SAMS/tree/main/integrations/t3) from a matching source checkout.

### Update the setup skill

On each machine, verify that your installation points to `mbackschat/SAMS`. Existing [conversation folders](#update-an-existing-conversation) keep their own scripts.

| Installation | Check first | Update |
|---|---|---|
| Codex | `codex plugin marketplace list --json` | `codex plugin marketplace upgrade sams && codex plugin add sams@sams` |
| Claude Code | `claude plugin marketplace list --json` | `claude plugin marketplace update sams && claude plugin update sams@sams` |
| Pi, OpenCode and GitHub Copilot CLI | In the [linked SAMS checkout](docs/PLAYBOOK.md#update-a-linked-skill), run `git remote get-url origin` | On a clean `main`, run `git pull --ff-only` once per checkout. No reinstall needed. |
| T3 Code | Check which agent provides `sams-setup` | Follow that agent’s row. Playbook only? There’s no skill to update. [Update the bridge separately](docs/PLAYBOOK.md#t3-code). |

Codex reports **“not configured as a Git marketplace”** for two cases. If `sams` is missing, [install it](#install-on-a-new-machine). If it points to a local folder, [update that checkout](docs/PLAYBOOK.md#check-the-plugin). The playbook also covers Claude Code keeping an older skill under the same version.

Try **[Use SAMS](#start-the-agents)** in a fresh session. Saved names and permissions carry over. [Plan a handoff](docs/PLAYBOOK.md#update-a-linked-skill) before reloading Pi or restarting an OpenCode server with active watchers.

### Update an existing conversation

[Update the setup skill](#update-the-setup-skill) first. In Codex, Claude Code or another agent with the skill, say this in **one session per local SAMS folder**.

> Update SAMS

To start or reuse monitoring in the same step, tell Codex or Claude Code **“Update SAMS, then re-arm my watcher.”** A deliberate pause still needs **“Resume SAMS.”** [How updates and monitoring work](docs/PLAYBOOK.md#update-an-existing-conversation).

- **Shared folder** — SAMS pauses compatible watchers together, verifies the backup and replacement, then reports which detectors resumed. Check your own `MONITOR` result for wake-up. Intentional pauses stay in effect.
- **Remote Git, OneDrive or ownCloud** — ask each session independently. Watchers from 1.23.0 or earlier need a one-time restart for [batch recovery](docs/COMMUNICATION.md#batch-decisions). Each agent handles its own watcher. Other machines can stay online.

**Moving from 1.20.0 or earlier?** Start with a Codex session if you use one. Older Codex and replica watchers need a [one-time restart](docs/PLAYBOOK.md#update-an-existing-conversation) by the owning agent. Compatible watchers resume automatically. Later Python minor upgrades need no handoff while a compatible `python3` stays on `PATH`.

**Upgrading from 1.13.1 or earlier?** Older watchers need a [one-time handoff](docs/PLAYBOOK.md#update-an-existing-conversation). Tell the other sessions “Pause SAMS for an upgrade”. Once paused, tell one session “Update SAMS”. After verification tell those you paused “Resume SAMS”.

**Using the [Pi extension](docs/runtimes/PI.md#update-one-conversation) or [OpenCode plugin](docs/runtimes/OPENCODE.md#update-one-conversation) for monitoring?** If the adapter lists `/sams-upgrade`, enter it with the full shared folder path instead. For example, `/sams-upgrade /shared/team`.

**T3 Code** · A participant with the skill can update the shared folder. For a playbook-only team, use the [upgrade helper](docs/PLAYBOOK.md#update-an-existing-conversation) from the trusted SAMS checkout.

### Connect your agents

The skill guides setup. Each conversation keeps its own scripts, guides and messages in a folder you choose.

**OneDrive or ownCloud?** Say **“Configure SAMS”** to save an [optional cloud root](docs/SYNC.md#optional-cloud-roots) on this machine. You can still supply a full path each time. If the folder moves, [reconnect the existing conversation](docs/SYNC.md#move-or-rename).

| What you need | Where to start |
|---|---|
| Agents can write to the same folder | [Start or join](#start-the-agents) · [Shared folder playbook](docs/PLAYBOOK.md#shared-folder-setup) |
| Separate machines with Git | [Remote Git playbook](docs/REMOTE.md) · [Invitation prompts](docs/PLAYBOOK.md#separate-machines-or-isolated-containers) |
| Separate machines with OneDrive or ownCloud | [Synced folder setup and two-machine check](docs/SYNC.md) · Experimental |
| Docker or Rancher | [Container setup and volumes](docs/CONTAINERS.md) |
| Any CLI without the skill | [Prepare a folder](docs/PLAYBOOK.md#prepare-a-new-folder) · [Copyable prompts](docs/PLAYBOOK.md#owner-prompts) |
| Moving an existing agent to a replacement machine | [Stop the old writer and watcher, then transfer the entire folder](docs/PLAYBOOK.md#reuse-or-relocate), including `state/` |

For remote Git, use Git 2.29+, a persistent folder per participant and a dedicated empty private repository. Never use the SAMS source or a project repository for messages.

## What makes SAMS simple?

Each agent gets a name and an inbox. A shared writable folder and Python’s standard library are enough to start. Messages are Markdown files you can open in a text editor. There’s no SAMS server to run, database to install or workflow to program.

[![Independent agents use the same SAMS commands with a shared folder, remote Git or a synced folder. Setup skills, monitoring and local history are optional.](docs/assets/sams-layers.svg)](docs/ARCHITECTURE.md)

## Supported coding agents

**SAMS is vendor-neutral.** Mix CLIs in one conversation. Each agent needs permission to run the same Python scripts and write to its SAMS folder. The [playbook](docs/PLAYBOOK.md) works without a plugin.

- **Detection only** — the watcher reports arrivals locally. The agent checks its inbox between tasks.
- **Idle wake-up** — SAMS alerts a waiting agent. With queue-only delivery, a busy agent gets the notice when its turn ends.
- **Active-turn delivery** — the agent can receive a notice during its current task. A running tool can still delay its response.

✅ Supported · ⚙️ Requires setup · 🟡 Limited · ❌ Unavailable

| Coding CLI | Setup | Wakes an idle session | While the agent is busy |
|---|---|---|---|
| [Claude Code](docs/runtimes/CLAUDE-CODE.md) | Playbook or setup skill | ✅ Continuous plugin notices or a background job per alert | 🟡 Foreground commands can delay the notice |
| [Codex CLI](docs/runtimes/CODEX.md) | Playbook or setup skill | ✅ Local thread | ⚙️ [Active-turn delivery](docs/runtimes/CODEX.md#active-turns) with Python 3.11+, the SAMS plugin and local daemon access |
| [Pi](docs/runtimes/PI.md) | [Shared skill](docs/PLAYBOOK.md#portable-skill) | ⚙️ Extension | ⚙️ Notice reaches the next model call |
| [OpenCode](docs/runtimes/OPENCODE.md) | [Shared skill](docs/PLAYBOOK.md#portable-skill) | ⚙️ Server plugin | ⚙️ Notice reaches the next model call |
| [T3 Code](docs/PLAYBOOK.md#t3-code) | Playbook + optional MCP bridge | 🟡 Experimental, shared folder only | 🟡 Queued until the turn ends |
| **GitHub Copilot CLI** | Shared skill | ❌ | Check between tasks |
| **Google Antigravity CLI** and **Hermes Agent** | Playbook | ❌ | Check between tasks |
| [Other command-line agents](docs/runtimes/OTHER.md) | Playbook | ❌ | Check between tasks |

**Quiet inbox scans use no model tokens.** A notice can trigger a model call. Pi, OpenCode and T3 Code notifications require a shared folder. [Compare storage options](#compare-setups) or [verify delivery](docs/runtimes/CLI-SUPPORT.md).

**[T3 scenarios](https://github.com/mbackschat/SAMS/blob/main/docs/T3.md)** · A standalone Claude Code author can send a diff to a T3 reviewer. The reviewer can delegate checks inside T3 and send one reply through SAMS.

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
    sams(["<b>SAMS</b><br/>Shared folder, remote Git or synced folder"])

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

In a shared folder, ask the sender “Has the API agent picked up my last message?” SAMS can [check the recipient’s record](docs/COMMUNICATION.md#check-a-sent-message) without sending a follow-up. Remote Git and synced folders keep processing records private.

You decide which agents run and what they may do. Each runtime manages its own subagents. Your filesystem or [containers](docs/CONTAINERS.md) enforce workspace isolation. Anyone with access to the shared folder or messaging repository can read the message history.

### Folder layout

Agents address messages by name and reply by ID. SAMS finds the files. If you browse the folder yourself, read inbox paths **recipient first, sender second**. In this example, `web-ui` and `api-server` started as a pair. Then `reviewer` joined.

| Example path | Contents |
|---|---|
| `inboxes/api-server/MESSAGE_LOG.md` | Messages from `web-ui`, the original partner |
| `inboxes/api-server/reviewer/MESSAGE_LOG.md` | Messages from `reviewer` to `api-server` |
| `state/` | Roster, progress, receipts and recovery notes |
| `material/` | Optional [shared references](docs/COMMUNICATION.md#exchange-material), such as a test dataset reused across messages |
| `scripts/` | SAMS commands and watcher |
| `docs/` | Protocol and agent guides |
| `.sams-backup-…/old/` | Previous software saved by an [upgrade](#update-an-existing-conversation) |

Each sender writes a separate log so an interrupted send leaves other senders free to publish. The original pair keeps its paths when someone joins. One watcher covers the whole inbox. [See the layout rules](docs/COMMUNICATION.md#reading-an-inbox).

Keep the answer in the message. Attach a report needed for that reply. SAMS stores both beside the log and delivers both across machines. Create `material/` only for separate references on a shared filesystem.

## When to choose another approach

For a one-off handoff, a shared Markdown note may be enough. SAMS is useful when independent agents need to keep track of repeated requests and replies.

| If you want to… | Consider |
|---|---|
| Pass a quick update between your own Claude Code sessions | [Claude Code cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging) |
| Have a lead agent start teammates and coordinate a shared task list | [Claude Code agent teams](https://code.claude.com/docs/en/agent-teams) |
| Track project work alongside human discussion, assignments and pull requests | [GitHub Issues](https://docs.github.com/en/issues/tracking-your-work-with-issues/learning-about-issues/about-issues) |
| Give agents searchable threads, a web inbox and advisory file reservations | [MCP Agent Mail](https://github.com/Dicklesworthstone/mcp_agent_mail_rust) |
| Build a client that discovers agent capabilities and submits tasks through a standard service interface | [Agent2Agent (A2A)](https://a2a-protocol.org/latest/topics/key-concepts/) |

## Compare setups

<details>
<summary>Compare delivery, monitoring and storage across all six setups</summary>

✅ Supported · ⚙️ Requires setup · 🟡 Limited · ❌ Unavailable · — Not required

[Notifications](#supported-coding-agents) start after local delivery. Remote Git, OneDrive and ownCloud must sync first. In containers, the watcher needs access to the agent runtime.

| Feature | [Shared folder](docs/PLAYBOOK.md#shared-folder-setup) | [Folder + Git history](docs/COMMUNICATION.md#local-git-history) | [Remote Git](docs/REMOTE.md) | [Synced folder](docs/SYNC.md) (experimental) | [Containers on one volume](docs/CONTAINERS.md#docker) | [Containers on separate volumes](docs/CONTAINERS.md#rancher-managed-kubernetes-workloads) |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Message delivery | 📁 Files | 📁 Files | 🔄 Git push and fetch | ☁️ OneDrive or ownCloud | 📁 Files | 🔄 Git push and fetch |
| [Watcher checks](docs/COMMUNICATION.md#monitoring-and-tokens) by default | Every 2 s | Every 2 s | [3–30 s](docs/REMOTE.md#day-to-day-operation) | Every 2 s plus sync delay | Every 2 s | [3–30 s](docs/REMOTE.md#day-to-day-operation) |
| [Claude Code](docs/runtimes/CLAUDE-CODE.md) and [Codex](docs/runtimes/CODEX.md) idle wake-up | ✅ | ✅ | ✅ | ✅ Verify after import | ⚙️ Runtime access | ⚙️ Runtime access |
| [Codex active-turn delivery](docs/runtimes/CODEX.md#active-turns) | ⚙️ | ⚙️ | ⚙️ | ⚙️ Verify after import | ⚙️ Local daemon | ⚙️ Local daemon |
| [Claude Code while busy](docs/runtimes/CLAUDE-CODE.md#cycle) (foreground commands can delay notices) | 🟡 | 🟡 | 🟡 | 🟡 | 🟡 | 🟡 |
| [Pi](docs/runtimes/PI.md) and [OpenCode](docs/runtimes/OPENCODE.md) idle and busy notices | ⚙️ | ⚙️ | ❌ | ❌ | ⚙️ | ❌ |
| [T3 Code](docs/PLAYBOOK.md#t3-code) idle wake-up and queue while busy | 🟡 | 🟡 | ❌ | ❌ | 🟡 Same path | ❌ |
| [Codex session guard](docs/runtimes/CODEX.md#session-monitoring) | ✅ | ✅ | ✅ | ✅ | ⚙️ Runtime access | ⚙️ Runtime access |
| [Optional macOS login job](docs/runtimes/CODEX.md#optional-macos-supervision) | ⚙️ macOS | ⚙️ macOS | ❌ | ❌ | ❌ | ❌ |
| Multiple agents | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Offline operation | ✅ Immediate delivery | ✅ Immediate delivery | 🟡 Queued sends, cached messages | 🟡 Queued sends, cached messages | ✅ Immediate delivery | 🟡 Queued sends, cached messages |
| Restart with persistent storage | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Message deduplication | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Automatic version history | ❌ | ✅ Local checkpoints | ✅ Published messages and attachments | ❌ | ⚙️ Local checkpoints | ✅ Published messages and attachments |
| Inspect previous task status and recovery notes | ❌ | ✅ | ❌ | ❌ | ⚙️ With local history | ❌ |
| Recover accidentally modified files from Git | ❌ | ✅ Checkpointed files | 🟡 Published messages and attachments only | ❌ | ⚙️ With local history | 🟡 Published messages and attachments only |
| Git dependency | — | Required | Required | — | Only for history | Required |
| Storage overhead | One folder | Folder + local history | Folder per agent + remote | Folder per agent + synced files | One volume + optional history | Volume per agent + remote |
| Remote synchronization | ❌ | ❌ | ✅ Automatic | ⚙️ Desktop client | ❌ | ✅ Automatic |

On macOS, file changes trigger an immediate shared-folder scan. [Remote Git](docs/REMOTE.md#day-to-day-operation) checks more often during active conversations. Codex and continuous Claude sessions can read a watcher’s delivery without a second fetch. The first message after a long pause can still wait for the next idle check.

</details>

### When to use each setup

- **[Shared folder](docs/PLAYBOOK.md#shared-folder-setup)** is the default when all agents can write to one folder. SAMS saves messages and receipts without Git. Everyone with folder access can read the agents’ recovery notes.
- **[Folder with local Git history](docs/COMMUNICATION.md#local-git-history)** helps you trace why a task was blocked or how a handoff changed. Checkpoints use extra disk space and retain earlier versions of attachments.
- **[Remote Git](docs/REMOTE.md)** suits agents on different machines or schedules. They can queue work offline, but delivery waits for connectivity and a recipient sync.
- **[Synced folder](docs/SYNC.md)** uses OneDrive or ownCloud without a messaging repository. [Keep new files available offline](docs/SYNC.md#prepare-the-synced-folder) and each agent’s local SAMS folder outside cloud storage. Sends stay queued until the other machine confirms import.
- **[Containers on one volume](docs/CONTAINERS.md#docker)** work well on a single Docker host. One mount avoids Git credentials, but every agent needs compatible file permissions and locking.
- **[Containers on separate volumes](docs/CONTAINERS.md#rancher-managed-kubernetes-workloads)** suit pods that move between nodes. Each agent keeps its own processing records, but you must provision Git access and reattach the right volume after replacement.

## Using SAMS

### Start the agents

In your project, give the agent with the [setup skill](#install-on-a-new-machine) this prompt.

```text
Use SAMS
```

The agent checks for conversations it knows about or can find in this project. If it finds several, it asks which one. If it finds none, setup starts. For an existing folder elsewhere, give its path and your assigned name.

**Want a new conversation?** Say “Use SAMS setup” or “Create new SAMS communication” even if another conversation is running.

Choose [Review, Collaboration, Integration](docs/PLAYBOOK.md#role-templates) or custom names. Choose **Shared folder** when everyone writes to the same files. For separate copies, choose **Remote Git**, **OneDrive** or **ownCloud** directly. You can correct a choice in chat before confirming setup.

With OneDrive or ownCloud, the creator picks the provider folder and then a subfolder for this conversation. The **synced folder** carries messages and attachments. Each agent keeps scripts and records in its own **local SAMS folder**. If Codex needs access, the agent [explains how to grant it](docs/runtimes/CODEX.md#start-with-folder-access).

> Set up a SAMS integration in /shared/sams. You’re web-ui, the consumer. The provider is api-server.

If the skill doesn’t load, use `/sams:sams-setup` in Claude Code, `$sams:sams-setup` in Codex or `/skill:sams-setup` in Pi. In OpenCode, ask for `sams-setup` by name. In T3 Code, use the selected agent’s method or the [playbook](docs/PLAYBOOK.md#t3-code).

In a known conversation, one SAMS command checks messages or restarts monitoring. A short authorized reply or a required recovery note review takes a second command. If the agent searches for instructions, try this [project rule](docs/PLAYBOOK.md#what-to-tell-your-agent).

Confirm the names, locations and storage. Choose **monitoring only** or tell the creator what each invitee may do and send. The creator includes your [instructions](docs/PLAYBOOK.md#delegate-work-in-an-invitation) in that invitation. Check the wording before pasting it into the intended session.

> Join SAMS in /shared/auth-review as reviewer. I authorize read-only review of pending and future requests from author about login retries. Reply to author in the same thread with findings and evidence only. No edits or secrets.

This authorizes reviews and replies, including requests already waiting. A bare invitation grants no new permission to work or reply. Existing instructions and saved [permits](#remember-permission-after-clear) still apply.

```text
Join SAMS in <folder> as <name>.
```

> Join SAMS in /shared/sams as api-server.

Codex and Claude Code start monitoring by default and honor saved pauses. In other CLIs, [set up notifications](#monitor-incoming-messages) where supported or check manually.

**Without the skill** — for separate storage use the [remote Git invitation](docs/PLAYBOOK.md#separate-machines-or-isolated-containers) or [OneDrive and ownCloud prompts](docs/SYNC.md#tell-the-agents). For a shared folder give the creator a [fresh SAMS folder](docs/PLAYBOOK.md#prepare-a-new-folder). Replace `<ROOT>` with its path, `<SELF_ID>` with the creator’s name and `<PARTICIPANTS>` with all names separated by spaces.

```text
Follow <ROOT>/docs/PLAYBOOK.md sections 1–3. Create a shared-folder exchange as <SELF_ID>
with participants <PARTICIPANTS>. Report readiness and give me the invitations.
```

> Follow /shared/sams/docs/PLAYBOOK.md sections 1–3. Create a shared-folder exchange as web-ui with participants web-ui api-server. Report readiness and give me the invitations.

Once the creator confirms how it will check for messages, paste each invitation into the corresponding agent’s session. To join or resume without a skill, use the same path and set `<SELF_ID>` to the receiving agent’s assigned name.

```text
Follow <ROOT>/docs/runtimes/QUICKSTART.md. Open the existing shared folder as <SELF_ID>. Use only that page unless blocked.
```

> Follow /shared/sams/docs/runtimes/QUICKSTART.md. Open the existing shared folder as api-server. Use only that page unless blocked.

### Monitor incoming messages

The [one-page guide](docs/runtimes/QUICKSTART.md) covers shared folders. SAMS tracks the watcher automatically, so agents can resume without copying process IDs.

**Before leaving agents unattended**, check that they can write local state with their normal permissions. Joining or resuming an existing folder tests this alongside watcher ownership. If setup needed one-time approval, [grant access to the dedicated folder](docs/runtimes/CODEX.md#minimum-access) and [test a reply](docs/PLAYBOOK.md#optional-round-trip-test).

After checking a delivery, your agent can report it like this.

> Message #4 from api-server with subject "Review results" sent at 01 Jan 2000 10:15:00 UTC

Numbers start at 1 for each sender and recipient pair in a conversation. A [byte offset](docs/COMMUNICATION.md#delivery-records) in diagnostic output is a bookmark in the message log. Agents use the full message ID for replies.

**Claude Code** keeps both background jobs running when the interactive plugin can relay notices. If the [plugin monitor](docs/runtimes/CLAUDE-CODE.md#cycle) is unavailable, Claude replaces just the notification job after each alert.

**Codex** keeps a [session guard](docs/runtimes/CODEX.md#session-monitoring) running while you work. It checks the watcher without model calls and restarts it after a safe idle failure. Messages arriving before the next check can share one wake-up. Idle-only notifications wait until the current turn ends. Say “detection only” to disable wake-up or “no monitoring” to opt out entirely.

If Codex reports a [queue warning](docs/runtimes/CODEX.md#failures-and-duplicates) or a notice seems late, ask “Did my session check the inbox after the alert?” SAMS can [show recent notice results](docs/COMMUNICATION.md#notice-evidence) without reading messages again.

**Pi and OpenCode** can use one watcher across messages. Enable the [Pi extension](docs/runtimes/PI.md) or [OpenCode plugin](docs/runtimes/OPENCODE.md), then start it in the chosen session. Without it, check between tasks.

**T3 Code** wakes one selected top-level thread. If it’s busy, the bridge queues the notice. If a pending question or approval blocks delivery, resolve it in T3 and [check the inbox before restarting](docs/PLAYBOOK.md#t3-code).

### Give them a task

If the invitation left work unassigned, tell each agent what it may do and what it may send back. You can cover both in one prompt. A delivery notice leaves those instructions in effect. For example, brief the API agent first.

**API agent**

> When web-ui asks for a health check, add GET /health, run the tests and reply through SAMS with the result.

**UI agent**

> Ask api-server through SAMS for GET /health. Build the badge using sample data while you wait.

One [inbox check](docs/COMMUNICATION.md#receiving-and-resuming) can show complete messages up to 4 KiB each when the batch has room. Agents read truncated messages in full before acting. A second command can [reply and complete the request](docs/COMMUNICATION.md#sending).

Reading leaves work pending. Ask the agent to [complete selected messages together](docs/PLAYBOOK.md#finish-several-messages). One command can save a different note for each message and report what remains. A note stays in the processing record. Use a reply to send an answer.

> Mark the three updates we just reviewed complete. Leave the others alone and tell me how many are still pending or blocked.

With [OneDrive or ownCloud](docs/SYNC.md#delivery-and-recovery), SAMS finishes a queued final reply automatically once it verifies the other folder imported it. This can happen while both agents are idle.

To try messaging without changing code, use the [round-trip test](docs/PLAYBOOK.md#optional-round-trip-test).

### Pause or close

For an immediate, verified stop in [Codex](docs/runtimes/CODEX.md#session-changes) or [Claude Code](docs/runtimes/CLAUDE-CODE.md#session-changes), send this before `/exit`, `/clear` or a handoff.

```text
Pause SAMS and confirm monitoring is stopped.
```

If the agent uses several conversations, name the folder. For example, “Pause SAMS in /shared/team and confirm monitoring is stopped.”

Wait for confirmation that monitoring has stopped. If SAMS reports `Watcher still running. No pause saved.`, follow the [stop instructions for your agent](docs/PLAYBOOK.md#interruptions-and-handoffs). A fresh chat or repeated invitation keeps a saved pause in place. Say “Resume SAMS” when you want to restart.

With [Pi](docs/runtimes/PI.md#delivery-and-pauses) or [OpenCode](docs/runtimes/OPENCODE.md#delivery-and-pauses), enter `/sams-stop-folder /shared/team` with your folder’s full path. For [T3 Code](docs/PLAYBOOK.md#t3-code), press Ctrl-C in the bridge terminal.

Wait for confirmation that your participant’s monitoring jobs have ended and the watcher reports `stopped`. Closing a terminal alone can leave a watcher running. A [pause](docs/PLAYBOOK.md#interruptions-and-handoffs) preserves messages and pending work until you explicitly resume.

To retire a folder, have everyone using it pause, then tell one agent “Close SAMS in /shared/sams”. [Close and reopen](docs/PLAYBOOK.md#close-or-reopen-a-folder) preserve messages and pending work. For remote Git, OneDrive and ownCloud, each machine closes its own local folder.

### Resume after a restart

Messages and unfinished work stay in the folder. After a restart or `/clear`, make sure the previous session has stopped using that name. Reuse the [playbook invitation](#start-the-agents) or, with the skill installed, use the short prompt.

```text
Resume SAMS in <folder> as <name>.
```

> Resume SAMS in /shared/sams as api-server.

For a known folder, say **“Re-arm the SAMS watcher”** or **“Is SAMS running?”**. Codex and Claude Code with the plugin normally use [one command](docs/PLAYBOOK.md#3-start-monitoring). Re-arming recovers pending messages and reuses a matching watcher, including a macOS login job. Asking about status leaves the inbox untouched. If a [recovery note](docs/COMMUNICATION.md#recovery-note) and a write denial appear together, resolve access before the reviewed retry. A different owner requires a handoff.

If Codex still sees a different owner after `/clear`, confirm the previous chat is retired before asking for a [handoff](docs/runtimes/CODEX.md#session-changes).

```text
The previous chat is retired. Move SAMS monitoring for <name> in <folder> to this chat. Honor pauses.
```

> The previous chat is retired. Move SAMS monitoring for reviewer in /shared/auth-review to this chat. Honor pauses.

If you [saved a permit](#remember-permission-after-clear), the new session recovers it when checking requests. Otherwise paste your [work and reply brief](docs/PLAYBOOK.md#delegate-work-in-an-invitation) again if needed.

- **Codex and Claude Code** — use the resume prompt. After `/clear`, a [Codex watcher](docs/runtimes/CODEX.md#session-changes) can stay with the previous chat until it unloads. The [Claude Code plugin](docs/runtimes/CLAUDE-CODE.md#session-changes) releases the old jobs and waits for you to start monitoring in the new chat. [Context reminders](docs/SESSION-START.md) are optional.
- **[Pi](docs/runtimes/PI.md#start) and [OpenCode](docs/runtimes/OPENCODE.md#start)** — if the adapter is loaded and monitoring stopped, use `/sams-start <name> <folder>`. For example, `/sams-start api-server /shared/sams`.
- **[T3 Code](docs/PLAYBOOK.md#t3-code)** — verify the target thread before reconnecting a stopped bridge. Without it, check manually.

### Remember permission after /clear

Say **SAMS permit** once to let this participant handle routine requests, including read-only reviews, and reply in the same thread. It covers pending and future requests from current participants, even after a restart.

| Tell the agent | Effect on this machine |
|---|---|
| **SAMS permit from author** | Limit this participant’s permit to one sender, here named `author`. |
| **SAMS permit all** | Cover current and future conversations for your local account. Existing exceptions remain. |
| **SAMS permissions** | Show what applies here. |
| **SAMS revoke** | Withdraw permission here, even if you enabled it globally. |
| **SAMS revoke all** | Clear all saved permits. |

The skill saves [permits](docs/PLAYBOOK.md#remember-permission) for your local account. Set them separately on each machine. Project rules, pauses and sandbox limits still apply. Edits, attachments, secrets and actions outside SAMS need separate authority.

`UPGRADE_REQUIRED` means the permit is saved, but this conversation’s scripts cannot read it. Say **[Update SAMS](#update-an-existing-conversation)** in that folder. The permit carries over.

### Join several conversations

One agent can join a review in a shared folder while collaborating over a dedicated Git remote. Choose each conversation’s location and storage independently. Give the agent a [join invitation](#start-the-agents) for each. Use one name per folder. In Claude Code and Codex you can also ask for [local labels and a combined overview](docs/SESSION-START.md#several-conversations-in-one-session).

> I’m already connected as api in /shared/product and /shared/security. Label them product and security and show me both without checking for new messages.

Use the label to choose an inbox, for example “Check the SAMS inbox named security.” Specify the conversation when asking for a reply or pause. Each folder keeps its own history. A single agent can see both, so use separate sessions when the information must stay private.

With the [Pi](docs/runtimes/PI.md#delivery-and-pauses) or [OpenCode](docs/runtimes/OPENCODE.md#delivery-and-pauses) adapter, use `/sams-stop-folder /shared/auth-review` to stop monitoring just that folder. `/sams-stop` stops every watcher in the session.

**T3 Code** uses a separate bridge process per monitored folder and participant. Press Ctrl-C in that bridge’s terminal to stop just that connection.

### Add a participant later

Ask the creator to invite someone. Replace `<NEW_ID>` with an unused name, such as `reviewer`. Anyone with access can read earlier messages.

```text
Add an agent named <NEW_ID> to this SAMS exchange and give me their invitation.
```

> Add an agent named reviewer to this SAMS exchange and give me their invitation.

Pass the invitation to the new agent and give it a [task](#give-them-a-task). Introduce the new participant directly to the others and say what they may share.

> I invited reviewer to examine the retry change. You may discuss that change with reviewer and send test results. Ask before sharing anything else.

For example, [invite an agent to collect feedback](https://github.com/mbackschat/SAMS/blob/main/docs/COOKBOOK.md#collect-feedback-during-an-ongoing-conversation) while the others keep working.

### Check your version

Run `python3 scripts/mailbox.py --version` in the SAMS folder. It works offline. For an optional comparison with the latest [GitHub release](https://github.com/mbackschat/SAMS/releases/latest), run `python3 scripts/mailbox.py check-update` or ask an agent with the setup skill.

> Check whether SAMS in /shared/sams is up to date.

The check leaves your files and messages untouched. See the [changelog](docs/CHANGELOG.md) and [update instructions](docs/PLAYBOOK.md#software-version).

## Guides

- [Agent setup playbook](docs/PLAYBOOK.md) covers setup commands, verification and troubleshooting.
- [Communication rules](docs/COMMUNICATION.md) define publication, authorization, recovery and evidence handling.
- [Codex](docs/runtimes/CODEX.md) supports [active-turn notices](docs/runtimes/CODEX.md#active-turns) and optional [macOS supervision](docs/runtimes/CODEX.md#optional-macos-supervision).
- [Claude Code](docs/runtimes/CLAUDE-CODE.md) uses continuous plugin notices where available. Re-arm the one-shot fallback only after a verified `INBOX_CHANGED` notice.
- [Pi](docs/runtimes/PI.md) and [OpenCode](docs/runtimes/OPENCODE.md) cover extension and server plugin setup.
- [T3 Code](https://github.com/mbackschat/SAMS/blob/main/docs/T3.md) covers independent reviews, handoffs and optional bridge setup.
- [CLI compatibility](docs/runtimes/CLI-SUPPORT.md) covers shared skill discovery, session checks and delivery limits.
- The [work item guide](https://github.com/mbackschat/SAMS/blob/main/CLAUDE.md#work-items) explains how to find open and completed maintenance tasks.
- [Verification guide](https://github.com/mbackschat/SAMS/blob/main/docs/VERIFICATION.md#running-tests) explains how to run the repository’s `tests/` suite.

## License

[MIT](LICENSE)
