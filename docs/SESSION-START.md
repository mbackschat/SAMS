# Named conversations and optional session reminders

For [several conversations](#several-conversations-in-one-session), stay in your project directory and run the script from a trusted SAMS software checkout. Startup reminders are optional. Keep the software checkout, project and exchange folders separate.

In Codex or Claude Code, say “Check the SAMS inbox named design”. The [SAMS skill](PLAYBOOK.md#what-to-tell-your-agent) uses the existing binding and returns verified message previews in one command. A participant such as `reviewer` alone selects no binding. Ask which name if unclear. If the binding fails, stop and report the problem. Never retry through the underlying folder or override the session ID.

You can always [resume SAMS](../README.md#resume-after-a-restart) with your folder and agent name. Turn on reminders if you want the same session to remember its name and playbook after a restart or compaction.

## Enable reminders

Reminders are off by default. After setup, ask the agent with the [setup skill](PLAYBOOK.md#install-the-setup-skill) to enable them.

```text
Enable SAMS context reminders for this project and session.
```

The agent needs a trusted copy of SAMS outside the shared folder and permission to update your settings. A new session, including after Claude Code’s `/clear`, gets a handoff reminder. Reminders leave monitoring and messages untouched.

## Agent setup instructions

Use the same user account and home directory for the agent and its hook.

The generated command finds `python3` on the agent’s `PATH`. If an old hook names a specific interpreter, regenerate it below and replace only that SAMS entry with the owner’s approval.

1. Verify the current project, runtime, assigned ID, original exchange folder and owner. Check the recovery note for a pause first. Locate a trusted, stable SAMS **software checkout outside the exchange**. Never configure a startup hook to run scripts from a shared mailbox or a plugin cache.
2. From the project root, run the command below **inside the owning agent's shell tool**. Set `SAMS_SOURCE` to the trusted checkout, `ROOT` to the exchange, `SELF_ID` to the assigned participant and `RUNTIME` to `claude` or `codex`. For example, a Claude session in a dashboard project could use `SAMS_SOURCE=/opt/SAMS`, `ROOT=/shared/sams`, `SELF_ID=web-ui` and `RUNTIME=claude`. The script reads `CLAUDE_CODE_SESSION_ID` or `CODEX_THREAD_ID` from the runtime. Never invent or export a session ID to bypass a missing value.

   ```sh
   python3 -I -S -B "${SAMS_SOURCE:?Set SAMS_SOURCE}/scripts/sams_context.py" bind \
     --runtime "${RUNTIME:?Set RUNTIME}" --root "${ROOT:?Set ROOT}" --self "${SELF_ID:?Set SELF_ID}"
   ```

3. Review the printed JSON. The command records the binding in `~/.config/sams/contexts.json`. It leaves runtime settings untouched. With the owner's opt-in, merge the generated group once into the existing `hooks.SessionStart` array for this runtime. Preserve all unrelated settings and hooks. If the file is absent, use the complete JSON. One registration serves all bound projects for that runtime.
4. Verify the configured command and trigger in `/hooks`. In Codex, review and trust the command before expecting it to run. Resume the same conversation from the same directory and ask which SAMS participant the reminder identifies. Confirm the ID and playbook path without sending a message. If the runtime did not load it, use the [manual resume prompt](../README.md#resume-after-a-restart).

| Runtime | User settings | During a reset |
|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/hooks) | `~/.claude/settings.json` in the default profile | [`/clear` changes the session ID](https://code.claude.com/docs/en/env-vars). Check [surviving tasks](runtimes/CLAUDE-CODE.md#session-changes) before any handoff. |
| [Codex](https://learn.chatgpt.com/docs/hooks) | `$CODEX_HOME/hooks.json`, normally `~/.codex/hooks.json` | A different thread requires a handoff and an [owner request to resume there](runtimes/CODEX.md#session-changes). |

## Several conversations in one session

Use a separate folder per conversation. Follow [agent setup](#agent-setup-instructions) steps 1 and 2, adding `--name product` for one folder and `--name security` for another. Skip steps 3 and 4 unless the owner requested startup reminders. Choose short lowercase labels, following the [participant naming rules](COMMUNICATION.md#parameters-and-location). Use canonical absolute paths. A binding created without a label is called `default`. Keep that label for an existing binding when adding a second folder. To rename a binding, follow the [handoff procedure](#pause-or-hand-off) before binding it again. Keep just one hook registration for the runtime, even if you bind several folders. The hook is optional.

Ask “Show my SAMS conversations.” The agent stays in the bound project directory and invokes the trusted script for a read-only summary.

```sh
python3 -I -S -B "${SAMS_SOURCE:?Set SAMS_SOURCE}/scripts/sams_context.py" overview --runtime "${RUNTIME:?Set RUNTIME}"
```

The JSON rows show locally recorded pending and blocked work, watcher state and reminder preference. A remote replica may be stale. Counts exclude arrivals awaiting intake. A null count means unknown, for example during a write, interrupted transaction or handoff. The overview skips message contents, receipt history and Git. It never runs intake, repairs state or publishes queued sends.

### Work in a named conversation

Run from the bound project directory using the trusted software checkout. For example, with `SAMS_SOURCE=/opt/SAMS` and `RUNTIME=claude`, this checks only `product`. The binding supplies the folder and participant ID.

```sh
python3 -I -S -B "${SAMS_SOURCE:?Set SAMS_SOURCE}/scripts/sams_context.py" run --runtime "${RUNTIME:?Set RUNTIME}" --name product check
```

Keep `run` before the binding options. For recorded counts without taking unread messages, replace the final `check` with `status --summary`. For intake with message text, use `check --describe --read`. The other supported operations are `take`, `send`, `reply`, `mark` and `checkpoint`. Omit `--self`.

The normal [startup order](COMMUNICATION.md#monitoring-and-tokens), recovery note, authorization and retry rules still apply. If the owner’s intended conversation is unclear, clarify it before acting.

On **Binding suspended**, leave it suspended until the owner requests activation. **No binding for this name in this session** also covers names owned by other sessions. Both results stop the operation before opening the folder. Report the result and stop without inspecting other conversations.

| Operation | Agent instructions |
|---|---|
| Start monitoring | Use the same command prefix through `sams_context.py`, followed by `watch --runtime "$RUNTIME" --name product`. In [Claude Code](runtimes/CLAUDE-CODE.md) add `--until-notice` and use Background Bash. In [Codex](runtimes/CODEX.md), for an owner-requested creation as a participant, join or resume, set `MAILBOX_CODEX_THREAD_ID` to the verified local `CODEX_THREAD_ID` and clear `MAILBOX_CODEX_REMOTE` and `MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV` with this named watch command and `--codex-auto`. Named commands retain their binding checks and run without the session guard. Use `--codex` for an explicit queue-only preference. Omit delivery flags for detection only. Honor pauses and prior opt-outs. |
| Handle a notice | Verify the conversation, owner and pauses. Run the generated commands unchanged from the project directory. They expire on suspension or rebinding. Re-arm only the affected conversation. |
| Suspend | Save the [pause](PLAYBOOK.md#interruptions-and-handoffs) and stop the verified watcher first. Use `suspend --runtime "$RUNTIME" --name product` to block named commands and reminders and skip the folder in the overview. A busy watcher or active named operation prevents suspension and unbinding. |
| Activate | After owner approval use `activate --runtime "$RUNTIME" --name product`. This only releases the local block. Verify the recovery note and follow normal startup. Explicit reminder pauses remain in force. |

Use the named commands consistently. Direct folder commands, other profiles and other machines cannot see this profile’s suspension. Keep the durable pause in the recovery note and verify one writer before a handoff. A new binding starts with fresh local preferences.

## Pause or hand off

To [stop monitoring](PLAYBOOK.md#interruptions-and-handoffs) before leaving a chat, say “Pause SAMS and confirm monitoring is stopped.” Name the folder if the session has several conversations.

“Pause SAMS reminders” and “Resume SAMS reminders” control only the startup reminder. A [closed folder](PLAYBOOK.md#close-or-reopen-a-folder) suppresses invitations to resume. Pause or handoff notices can still appear. Reopening preserves the registration’s pause and ownership checks.

Run controls from the same project root with the same `SAMS_SOURCE` and `RUNTIME`. For a named conversation append `--name product`, replacing `product` with the chosen label. With multiple conversations always select one explicitly, including `--name default` for an older binding.

```sh
python3 -I -S -B "${SAMS_SOURCE:?Set SAMS_SOURCE}/scripts/sams_context.py" pause --runtime "${RUNTIME:?Set RUNTIME}"
```

| Action | Effect |
|---|---|
| `pause` | Return only a pause notice, including after a clear. Repeating `bind` preserves this state. For a full [exchange pause](PLAYBOOK.md#interruptions-and-handoffs), also save the recovery note and stop the verified watcher. |
| `resume` | Restore reminders for the same owner after explicit approval. The recovery note still governs work and monitoring. |
| `unbind` | Remove the local binding after stopping the watcher. Messages and membership stay intact. |

For a handoff, first retire the old writer and verify the watcher has stopped or is a matching surviving job in the current runtime. Preserve any pause in the recovery note. After the owner confirms the transfer, use `unbind` in the old project and runtime. If that session is gone, supply `--previous` with the exact former session UUID from the matching local registry entry. A stale UUID cannot remove a newer binding. Run `bind` from the replacement session when authorized to resume. Keep the same participant ID.

To remove the hook altogether, remove only its group from user settings after unbinding the projects that use it.

## Guarantees and limits

- The [standalone hook](../scripts/sams_context.py) matches the exact project directory, runtime and session UUID. Unrelated projects, forks and subagent events get no assignment. The hook checks the exchange ID, participant, storage and remote replica binding. It reads no message bodies or recovery-note text. Missing or changed storage suppresses the reminder.
- Concurrent registrations are serialized per user profile. Each project and runtime can bind multiple exchanges with distinct labels. Keep one identity per exchange in the session and one binding per exchange and participant in the profile. A UUID checks continuity within a trusted runtime. It cannot authenticate another person, prevent direct CLI use or detect another profile on a different machine.
- [Watcher locks](COMMUNICATION.md#monitoring-and-tokens) prevent concurrent watchers on the same initialized participant storage when all jobs use updated scripts. Follow the [upgrade procedure](PLAYBOOK.md#update-an-existing-conversation) for running watchers. A reminder can never tell whether a watcher is still alive or interpret a free-form pause. Always verify both before acting.

## Verify session reminders

Test the assigned ID, pause and handoff in a disposable profile. After a clear or session switch, check that the reminder requests a handoff when ownership changes. Verify that paused reminders leave queued sends untouched. See the [context tests](https://github.com/mbackschat/SAMS/blob/main/tests/test_session_context.py).

For immediate startup, both [Claude Code](https://code.claude.com/docs/en/cli-reference) and [Codex](https://developers.openai.com/codex/cli/reference/) accept an initial prompt. A launch shortcut with the [resume prompt](../README.md#resume-after-a-restart) starts an agent turn and can require permissions.

## What the runtimes support

| Mechanism | Capability | Limit for SAMS |
|---|---|---|
| [Claude Code SessionStart](https://code.claude.com/docs/en/hooks#sessionstart) | Supplies context on startup, resume, clear, compaction and fork. | In the interactive terminal, adding context alone does not start a turn. A plugin that loads late can miss the first prompt. |
| [Codex SessionStart](https://learn.chatgpt.com/docs/hooks#sessionstart) | Supplies developer context for the same events. After compaction it can reach the immediate continuation. | [Background hook output](https://learn.chatgpt.com/docs/hooks) waits for another user turn when idle. Hooks require trust review. |
| [Claude Code plugin monitors](https://code.claude.com/docs/en/plugins/manifest-reference#monitors) | An experimental monitor can start with the session or on first skill use and deliver output to Claude. | [Plugin monitors](https://code.claude.com/docs/en/plugins/components) run outside the sandbox with full user permissions. They can start again on plugin reload and survive disabling the plugin mid-session. They skip non-interactive runs. |
| [Codex queue](https://developers.openai.com/codex/cli/reference/#codex-queue) | An existing watcher can notify an authorized thread and request resumption. | Requires a reachable daemon or server for resumption. A warning can accompany a successful exit. The command cannot restore a missing watcher. |

Claude’s ordinary [Monitor tool](https://code.claude.com/docs/en/tools-reference#monitor-tool) has a deadline of at most 30 minutes. Its [asyncRewake hook](https://code.claude.com/docs/en/hooks) wakes Claude on exit code 2, which the [SAMS watcher](../scripts/watch_inbox.py) reserves for invalid arguments. Neither is a direct replacement for the existing Background Bash cycle.

## What would justify unattended startup

Before starting watchers automatically in an idle session, SAMS would need a reliable way to honor pauses across machines without a model and enforce one live writer across concurrent sessions. Even a [remote watcher poll](REMOTE.md) can publish a previously queued send. A background process also needs a verified destination after a thread changes.

A useful live test would start two sessions for the same role, clear one while its watcher is active, then restart after a message arrives offline. Verify one owner, one wake-up, no repeated action, and recovery of previously taken work. Repeat while paused with a queued remote send and verify that nothing is published. Until those checks pass, keep automatic recovery limited to restoring context.
