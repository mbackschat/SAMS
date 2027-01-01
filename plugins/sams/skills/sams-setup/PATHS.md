# Local paths

## Python recovery

Keep the chat open. Use `python3` on PATH. Require Python 3.9+. On failure run the conversation’s `doctor --self SELF` (add `--codex` in Codex). If the owner requests their updated zsh profile, replace only the leading `python3` with `zsh -ic 'exec python3 "$@"' sams` for affected commands. Never execute profiles on a notice. Preserve pauses, ownership and working watchers. Follow `FOLDER/docs/runtimes/QUICKSTART.md` for recovery.

## Configure SAMS

From this skill’s directory run `python3 -ISB scripts/setup.py configure` once. It lists this machine’s mappings and checks directory access. No conversations are opened. Ask which provider, then the path of its existing root. For several accounts use distinct short lowercase names. Offer `work` as an example. Confirm the provider, name and path before saving.

```sh
python3 -ISB scripts/setup.py configure owncloud/work "/cloud/Work"
```

For OneDrive use `onedrive/work`. A path change requires `--replace "/cloud/Old"`. Explain first that all local replicas using that name need a verified rebind before syncing again. Preserve the old path for verification. Another account needs a different name. Never change a mapping to fix an ambiguous invitation.

## Create or join

If the owner gave a full path, use it directly. Otherwise inspect settings once with the command above. For one matching available account, propose it for creation or use it for the invitation’s relative path. Multiple matches? Ask which. With no match or settings access, ask for the full local path on join, or ask the creator for the provider root and subfolder separately. Never guess or save a setting implicitly.

For saved roots use `--owncloud @work --share Team/Review` or `--onedrive @work --share Team/Review`. If the invitation’s software lacks saved root support, use the full local path. Setup checks access and identity. An unavailable directory or a mismatch is a stop, never permission to initialize a replacement.

## Move or rename

Clarify local SAMS folder, provider root or shared subfolder. Preserve identity, pending work and intentional pauses. Stop affected writers, watchers, supervision and waiters with their owners. For a local move follow “Reuse or relocate” in the local folder’s `docs/PLAYBOOK.md`. If `rebind` is unavailable, update before moving the synced folder. Never reinitialize, edit records or run a second copy.

For a moved synced folder with full paths, use `python3 scripts/mailbox.py rebind --self SELF --sync-folder PATH`. Once `VERIFIED` and the owner confirms the destination, repeat with `--apply`. If already verified and approved, go straight to `--apply`. Require `OK REBIND` and `REBOUND`. Stop there. Report warnings and leave delivery unverified. For saved roots, named bindings or failures follow “Reconnect an existing replica” in `docs/SYNC.md`.
