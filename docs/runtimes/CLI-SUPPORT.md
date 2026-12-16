# Coding CLI compatibility

**Using SAMS today?** Start with the [playbook invitation](../PLAYBOOK.md#owner-prompts). An agent that can run Python 3.9+ and access its exchange can [check between tasks](OTHER.md). The [setup plugin](../PLAYBOOK.md#install-the-setup-skill) is available for Claude Code and Codex. For wake-up see [Claude Code](CLAUDE-CODE.md), [Codex](CODEX.md), [Pi](PI.md) or [OpenCode](OPENCODE.md).

## Portable skill verification

The [portable installer](../PLAYBOOK.md#portable-skill) exposes the same skill to multiple CLIs. Use the same join and resume prompts. If a CLI cannot find the skill, use the full playbook invitation. The [operating guide](QUICKSTART.md) covers the common startup checks.

| CLI tested on macOS, 2026-12-15 | How discovery was checked | Messaging evidence |
|---|---|---|
| OpenCode 2.5.1 | Queried [skill.list](https://opencode.ai/docs/build/api) on a fresh local server after startup. The first list was empty until loading finished. | Ran SAMS through `session.shell` in a disposable session. |
| Pi 1.10.0 | [RPC](https://docs.pi.dev/latest/rpc-commands) `get_commands` listed `skill:sams-setup`. | Ran SAMS through RPC `bash` from a different project. |
| GitHub Copilot CLI 1.0.127 | [copilot skill list](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference) listed the personal skill. | Discovery only. |

All three discovered one user-level symlink. The OpenCode and Pi shell test exchanged requests and replies in both directions in a local folder, repeating both final replies. The [checker](../../scripts/acceptance.py) matched four unique messages, two threads and eight receipts with no outstanding work. The test supplied the commands directly. Model-driven setup and session restoration remain unverified for these CLIs.

On 2026-12-16 the optional adapters woke idle [Pi 1.10.0](PI.md) and [OpenCode 2.5.1](OPENCODE.md) sessions in separate macOS tests. A loopback model simulator received the next notice after a busy shell call in both CLIs and a blocked model request in OpenCode. No quiet scan triggered a model request. The tests verify input to the model. Confirm idle delivery in your own session before relying on it.

For Antigravity and Hermes use the playbook until skill discovery is verified locally. Keep Hermes on the portable workflow. Its optional external skill directory can be writable by the runtime, and its session ID alone cannot distinguish the intended owner from delegated execution. A dedicated adapter would need additional ownership checks.

## Five-CLI evaluation order

These are research findings from 2026-12-15. All five document a way to load the same `sams-setup/SKILL.md`. The order favors reuse of existing setup, session ownership checks and monitoring. Adoption helps break close calls.

| Priority | CLI | Shared skill discovery | First runtime-specific check |
|---|---|---|---|
| 1 | OpenCode | [Reads the shared directory](https://opencode.ai/docs/skills/) | Verify the existing [session API](https://opencode.ai/docs/build/api) targets the authorized session on the intended server. Test a fork with the same project open. |
| 2 | Pi | [Reads the shared directory](https://docs.pi.dev/latest/skills) | Test a small [extension](https://docs.pi.dev/latest/extensions) with the current session ID and an idle turn triggered by a notice. Switch sessions while a notice is pending. |
| 3 | GitHub Copilot CLI | [Reads the shared directory](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills) | Test a read-only reminder using the [startup hook](https://docs.github.com/en/copilot/reference/hooks-reference) with session ID, directory and startup or resume event. |
| 4 | Google Antigravity CLI | [Reads the shared directory](https://antigravity.google/docs/customization-discovery/?tab=cli) | Test [session startup](https://antigravity.google/docs/hooks/?tab=cli) with matching conversation and root IDs. CLI 1.5.22+ exposes both, letting us check that a subagent cannot take over. |
| 5 | Hermes Agent | [Enable the shared directory](https://hermesagent.com/docs/user-guide/features/skills) through `skills.external_dirs`, or use the native skills folder | Check ownership before testing background job completion. [Tool subprocesses](https://hermesagent.com/docs/reference/environment-variables) including delegated runs receive a session ID. Verify behavior in the CLI separately from the [messaging gateway](https://hermesagent.com/docs/user-guide/messaging). |

The shared directory is `~/.agents/skills/`. Use one versioned source for the skill. Prefer a single trusted installation where discovery and permissions allow it. Check for an existing plugin or higher-priority copy first. Hermes can update writable external skills in place, so use a read-only shared source or a managed copy when necessary. Never let a shared exchange supply startup hooks.

### Why these five?

OpenCode combines substantial use with explicit session addressing. Pi offers a direct way to test idle delivery in the running process. Copilot closely matches the current startup and resume workflow. Antigravity exposes parent and child identities. Hermes is the test of whether SAMS can reuse Claude’s background job pattern with a different skill configuration.

In the [AgentsRoom 90-day sample](https://agentsroom.dev/llm-usage?days=90) ending December 14, 2026, 2,335 opt-in users recorded 493,771 launches. Beyond Claude and Codex the leaders were Antigravity (22,011), OpenCode (14,386), Grok (4,415), GitHub Copilot (2,411) and Oh My Pi (2,410). Pi (497) and Hermes (321) add the integration tests above. Launch counts describe this sample only. Repeated launches by one person count separately.

- [Grok](https://docs.grok.com/build/features/skills-plugins-marketplaces) also discovers the shared directory. Reconsider it after validating the common skill and plugin precedence.
- [Oh My Pi](https://github.com/can1357/oh-my-pi/blob/main/docs/skills.md) has similar [extension mechanisms](https://github.com/can1357/oh-my-pi/blob/main/docs/extensions.md) to Pi. Test it separately before claiming compatibility. Start with one of the two to cover more distinct runtime behaviors in the first five.

## What stays shared

1. **Messaging.** Use the same Python commands, folder layout, transport, watcher and recovery rules on every CLI. Keep the playbook invitation usable without a plugin, additional server or vendor SDK.
2. **Guided setup.** Verify that a clean profile discovers exactly one copy of the intended skill. Reuse the same prompts and [short operating guide](QUICKSTART.md) for shared folders. Keep installation and invocation differences in the runtime instructions.
3. **Optional automation.** Isolate runtime-specific session events and delivery behind small adapters. Validate the runtime, profile, project, current top-level session and selected exchange before enabling a target. Let each adapter validate its native IDs. Keep existing UUID checks for Claude and Codex. Unknown ownership requires manual handoff. Verify monitoring and idle delivery independently of startup events.

## Evidence required for each CLI

Use temporary profiles and projects. Verify a plain playbook join first, then the skill. Run the same [two-way exercise](../PLAYBOOK.md#optional-round-trip-test) with a known peer. Include pause, restart, a pending reply, an interrupted retry and a second session in the same project. Confirm exact messages and receipts, no duplicate watchers and no work during a pause. Record the version, permissions, commands, context read and owner interventions.

Report messaging, skill loading, detection, reminders and idle wake-up separately in the [README](../../README.md#supported-coding-agents). Require two idle deliveries to the intended session, with no intervention or stray delivery after handoff, before claiming automatic wake-up. If delivery cannot be verified, keep explicit checks available.
