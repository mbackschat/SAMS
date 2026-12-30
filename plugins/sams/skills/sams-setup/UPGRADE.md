# Upgrade one conversation

“Update SAMS” coordinates compatible watchers in one local folder. No extra pause prompt. Preserve prior pauses and opt-outs. If unclear, ask which folder and ID. Verify a requested release first. No intake during maintenance.

**Update and re-arm** in Codex or Claude Code uses `python3 -ISB <skill>/scripts/setup.py upgrade FOLDER SELF --rearm` once. After verification, require matching `MONITORING`. Honor pauses. For a clear reviewed note repeat the same command with all options and append `--reviewed-note TOKEN`. The retry verifies the installed copy. Saved login preferences apply only in the owning thread. Never infer them from notes.

Codex only, preserve explicit idle delivery with `--queue-only`. For an explicitly requested login job use `--macos` and the approved `--preview-bytes` if fixed.

For active Pi or OpenCode adapters, give the owner the exact `/sams-upgrade` command with the absolute shared folder path to enter in that session. Never infer the adapter session ID or stop other folders. For a stopped watcher use the regular helper.

Never stop another session's job, suggest PID signals or poll for a pause. Only older or incompatible watchers need a manual handoff.

| Result | Action |
|---|---|
| `CURRENT` or `VERIFIED` | Report software and your own `MONITOR` separately. Preserve prior pauses. |
| `RESUMED` | Only listed detectors resumed. Wake-up depends on `MONITOR` and matching ownership. |
| `MONITOR` | Report participant, state, owner and wake mode. If stopped, report the gap. If your active Claude detector lacks a waiter, restore only WAIT and verify. Honor pauses. |
| `RESTART_REQUIRED` | Files are current. Named peers restart their own affected jobs. Replace only your verified job in its original mode. |
| `STALE_SKILL` | Leave jobs alone. Load the updated skill in the owning runtime before retrying. Do not select an arbitrary cache path. |
| `UPGRADED` without `VERIFIED` | Report the installed version and any monitoring gap. Follow the diagnostic in the affected session. Do not repeat installation. |
| `WAIT_FOR` | You coordinate. Keep monitoring. Ask the user to tell the listed sessions “Pause SAMS for an upgrade”. After confirmation repeat the command here. |
| `YIELD_TO` | Pause your own verified job as below. Report paused and tell the user to say “Update SAMS” in the named session. Do not retry, ask that session to pause or resume before the user confirms the upgrade. |
| `WATCHER` | Pause your own verified job as below, then repeat the command here. Older Codex and replica watchers need a one-time restart for Python changes. Leave compatible jobs running. |
| Other `Busy` | Follow the diagnostic. Do not change monitoring or choose another updater. |

For `YIELD_TO` and `WATCHER`, require `owner=match`, match the printed status to your managed job and retain its mode. No second status call. In Codex send Ctrl-C to that job’s terminal and wait for exit. If input is closed, use the runtime’s stop control. If neither works, report the blocker and keep monitoring. Never signal a PID from a record. For login supervision follow the Codex guide. In Claude Code stop your matching waiter and collector with TaskStop.

- Only add `--download` with permission. Trust `VERIFIED`. Never scan files or rerun to confirm. If blocked before replacement, restore monitoring you paused once the original installation is known safe. Report any monitoring gap.
- After `VERIFIED`, `CURRENT` or verified `ROLLED_BACK`, restore only jobs you paused, in their original mode. In Codex use `tty=true`. Require `MONITORING`, matching ownership and wake mode. Never repeat setup or start twice. For other modes see `docs/runtimes/QUICKSTART.md`. Remind other owners to resume.
- After abrupt interruption, leave writers stopped and repeat the same upgrade with the original skill and identity. Parked watchers wait for recovery automatically. If recovery fails, preserve the folder including `.sams-upgrade` and report the gap. Never initialize or reset state.
