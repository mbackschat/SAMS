# Optional session startup for SAMS

Research, 2026-12-15. SAMS currently installs no startup hook or service. For a live exchange, follow [resume monitoring](PLAYBOOK.md#resume-monitoring). The findings below come from the runtime documentation and the SAMS watcher code. Live hook delivery has not been tested.

## Recommendation

Offer an opt-in **reminder on the next turn** for a specific project and participant. Both runtimes can restore a short instruction when a conversation starts or loses context. Let the agent run the existing [startup checks](COMMUNICATION.md#monitoring-and-tokens) before it takes messages or starts a watcher. Keep the setup skill usable on its own.

For example, after a clear the agent could receive this reminder.

> This project uses SAMS at /shared/sams. You were assigned api-server. Follow /shared/sams/docs/PLAYBOOK.md to resume monitoring. Confirm ownership and honor pauses before intake. Check for an existing watcher.

For someone who wants monitoring to start as soon as they open an interactive CLI, the simpler option is a launch shortcut with a filled-in [resume prompt](../README.md#resume-after-a-restart). Both [Claude Code](https://code.claude.com/docs/en/cli-reference) and [Codex](https://developers.openai.com/codex/cli/reference/) accept an initial prompt. This starts an agent turn, can require permissions and covers only sessions opened through that shortcut.

## What the runtimes support

| Mechanism | Capability | Limit for SAMS |
|---|---|---|
| [Claude Code SessionStart](https://code.claude.com/docs/en/hooks#sessionstart) | Supplies context on startup, resume, clear, compaction and fork. | In the interactive terminal, adding context alone does not start a turn. A plugin that loads late can miss the first prompt. |
| [Codex SessionStart](https://learn.chatgpt.com/docs/hooks#sessionstart) | Supplies developer context for the same events. After compaction it can reach the immediate continuation. | [Background hook output](https://learn.chatgpt.com/docs/hooks) waits for another user turn when idle. Hooks require trust review. |
| [Claude Code plugin monitors](https://code.claude.com/docs/en/plugins/manifest-reference#monitors) | An experimental monitor can start with the session or on first skill use and deliver output to Claude. | [Plugin monitors](https://code.claude.com/docs/en/plugins/components) run outside the sandbox with full user permissions. They can start again on plugin reload and survive disabling the plugin mid-session. They skip non-interactive runs. |
| [Codex queue](https://developers.openai.com/codex/cli/reference/#codex-queue) | An existing watcher can notify an authorized thread and request resumption. | Requires a reachable daemon or server for resumption. A warning can accompany a successful exit. The command cannot restore a missing watcher. |

Claude’s ordinary [Monitor tool](https://code.claude.com/docs/en/tools-reference#monitor-tool) has a deadline of at most 30 minutes. Its [asyncRewake hook](https://code.claude.com/docs/en/hooks) wakes Claude on exit code 2, which the [SAMS watcher](../scripts/watch_inbox.py) reserves for invalid arguments. Neither is a direct replacement for the existing Background Bash cycle.

## Boundaries for an opt-in reminder

- **Keep the choice local.** Use a reviewed, user-controlled hook with an explicit project path, exchange identity, root and participant ID. Skip unrelated projects, forks and subagents. A second session in the same project must never silently claim a role. Removing the binding should disable future reminders without touching messages.
- **Keep startup read-only.** Return a short pointer to the local playbook. Never copy inbound text or recovery notes into privileged instructions, run code from shared storage or invoke mailbox commands from the hook. Even a [remote watcher poll](REMOTE.md) can publish a previously queued send. An intentional stop currently lives in a [free-form recovery note](COMMUNICATION.md#recovery-note).
- **Preserve ownership.** After a clear or compaction, check for a surviving watcher. On replacement, verify that the previous writer has stopped. A new Codex thread needs separate delivery authorization. Leave monitoring stopped on a pause, missing storage or ambiguous ownership.
- **Keep a manual fallback.** If the hook is absent, untrusted or blocked, the original resume prompt still works. Avoid requiring bundled hooks for the setup plugin. The [Codex packaging guide](https://developers.openai.com/plugins/build/plugins/#bundled-mcp-servers-and-lifecycle-hooks) excludes plugins with lifecycle hooks from the public directory.

## What would justify unattended startup

Before starting watchers automatically in an idle session, SAMS would need a reliable way to honor pauses without a model and enforce one live owner across concurrent launches. Current [storage locks](../scripts/mailbox_store.py) protect individual operations. They do not reserve a participant for a session. A background process also needs a verified destination after a thread changes.

A useful live test would start two sessions for the same role, clear one while its watcher is active, then restart after a message arrives offline. Verify one owner, one wake-up, no repeated action, and recovery of previously taken work. Repeat while paused with a queued remote send and verify that nothing is published. Until those checks pass, keep automatic recovery limited to restoring context.
