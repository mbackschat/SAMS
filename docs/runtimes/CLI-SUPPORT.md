# Coding CLI compatibility

**Using SAMS?** Start with the [playbook invitation](../PLAYBOOK.md#owner-prompts). An agent that can run Python 3.9+ and access its exchange can [check between tasks](OTHER.md). The [setup plugin](../PLAYBOOK.md#install-the-setup-skill) is available for Claude Code and Codex. For wake-up see [Claude Code](CLAUDE-CODE.md), [Codex](CODEX.md), [Pi](PI.md), [OpenCode](OPENCODE.md) or [T3 Code](../PLAYBOOK.md#t3-code).

## Setup questions

Follow [Guided setup](../PLAYBOOK.md#guided-setup). Use the question tool exposed in this session. If none is available, present the same choices as a numbered list in chat and wait for a reply. Never interpret a default, cancellation or missing reply as consent.

| CLI | How to ask |
|---|---|
| Claude Code | Use [`AskUserQuestion`](https://code.claude.com/docs/en/hooks#tools-that-require-user-interaction) for choices. |
| Codex | Use [`request_user_input`](https://github.com/openai/codex/blob/main/codex-rs/collaboration-mode-templates/templates/default.md) or `request_user_input_async` when available. For asynchronous tools, wait for the actual answer before continuing setup. |
| OpenCode | Use [`question`](https://opencode.ai/docs/tools/#question) in interactive clients. |
| Pi and other CLIs | Use chat unless a question tool is available. Pi’s [extension UI](https://docs.pi.dev/latest/extensions) is optional. No extra extension is required. |

## Verify skill discovery

Install the [portable skill](../PLAYBOOK.md#portable-skill) from a trusted checkout. Check for an existing plugin or a higher-priority copy first. Open a fresh session and confirm that exactly one copy is available. If discovery fails, use the [full invitation](../PLAYBOOK.md#owner-prompts).

| CLI | Where to check | How to receive messages |
|---|---|---|
| OpenCode | Inspect [skill.list](https://opencode.ai/docs/build/api) after startup. An early list can be empty. | Enable the [server plugin](OPENCODE.md) for a shared folder. Check the target session before enabling a fork. |
| Pi | Use `/skill:sams-setup` or check [RPC](https://docs.pi.dev/latest/rpc-commands) `get_commands`. [Project skills](https://docs.pi.dev/latest/skills) need project trust. The user installation works with `--no-approve`. | Use the [extension](PI.md) for a shared folder. Verify ownership again after switching sessions. |
| T3 Code | Use a full playbook invitation in the chosen top-level thread. | [Experimental bridge](../PLAYBOOK.md#t3-code) for a shared folder. Otherwise check manually. |
| GitHub Copilot CLI | Run [copilot skill list](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference). | Use [explicit checks](OTHER.md). |
| Google Antigravity CLI | Check [skill discovery](https://antigravity.google/docs/customization-discovery/?tab=cli) in your profile. | Use the playbook and explicit checks. |
| Hermes Agent | Check the [skills directory](https://hermesagent.com/docs/user-guide/features/skills) or `skills.external_dirs`. Prefer a read-only source if the runtime can modify external skills. | Use explicit checks. A [session ID](https://hermesagent.com/docs/reference/environment-variables) can also reach delegated tools. Verify ownership independently. |

## What stays shared

1. **Messaging.** Use the same Python commands, folder layout, transport, watcher and recovery rules on every CLI. Keep the playbook invitation usable without a plugin, additional server or vendor SDK.
2. **Guided setup.** Verify that a clean profile discovers exactly one copy of the intended skill. Reuse the same prompts and [short operating guide](QUICKSTART.md) for shared folders. Keep installation and invocation differences in the runtime instructions.
3. **Optional automation.** Isolate runtime-specific session events and delivery behind small adapters. Validate the runtime, profile, project, current top-level session and selected exchange before enabling a target. Let each adapter validate its native IDs. Keep existing UUID checks for Claude and Codex. Unknown ownership requires manual handoff. Verify monitoring and idle delivery independently of startup events.

## Evidence required for each CLI

Use temporary profiles and projects. Verify a plain playbook join first, then the skill. Run the same [two-way exercise](../PLAYBOOK.md#optional-round-trip-test) with a known peer. Include pause, restart, a pending reply, an interrupted retry and a second session in the same project. Confirm exact messages and receipts, no duplicate watchers and no work during a pause. Record the version, permissions, commands, context read and owner interventions.

Report messaging, skill loading, detection, reminders and idle wake-up separately in the [README](../../README.md#supported-coding-agents). Require two idle deliveries to the intended session, with no intervention or stray delivery after handoff, before claiming automatic wake-up. If delivery cannot be verified, keep explicit checks available.
