# SAMS — Simple Agent Messaging System

SAMS gives two coding agents a shared mailbox on a local filesystem. Each participant gets a Markdown inbox, a recovery note and a record of unfinished work. The agents can run in different projects and use different runtimes. A quiet watcher detects new mail without calling a model.

- [Agent setup playbook](docs/PLAYBOOK.md) provides copy-ready prompts to create, join and verify an exchange.
- [Communication rules](docs/COMMUNICATION.md) define publication, authorization, recovery and evidence handling.
- [Codex](docs/runtimes/CODEX.md) can queue notices to a specific thread.
- [Claude Code](docs/runtimes/CLAUDE-CODE.md) uses background job completion and re-arms after each notice.
- [Other runtimes](docs/runtimes/OTHER.md) use detection and safe-boundary checks.

## Set up an exchange

Use a separate copy of the bundle for each collaboration. Run the following from the bundle root containing `scripts/` and `docs/` with Python 3.9+ on macOS or Linux. Both agents need read and write access to this same folder. There are no Python packages to install.

```sh
python3 scripts/mailbox.py init --participants web-ui api-server
```

Choose distinct stable IDs of 1–64 lowercase ASCII letters, digits, hyphens or underscores, starting with a letter or digit. The example uses `web-ui` and `api-server`. Repeating setup checks the exchange and preserves the configured mode. An existing manual exchange stays on the [manual workflow](docs/COMMUNICATION.md#manual-exchanges). Start a fresh exchange to use the CLI.

### Optional Git history

Local mode works without Git. To enable private history for a new exchange or an idle initialized exchange, run the following with Git installed.

```sh
python3 scripts/mailbox.py init --participants web-ui api-server --storage git
```

SAMS creates a **dedicated bare Git repository for each exchange** at `state/exchange/history.git`, inside the ignored data directory. It never uses the SAMS software repository for messages. A unique exchange ID binds that repository to its own configuration. Missing, redirected or unrelated history requires reconciliation. There is no fallback to the enclosing checkout.

Both agents use the same commands in either mode. The baseline includes both participants. Later checkpoints cover only the writer's changes. No remote, push or participant branch is involved. Publication and processing survive a failed checkpoint.

After interrupted adoption, repeat the Git setup command with both writers idle. SAMS activates the new mode only after recording the baseline. Switching an established Git exchange back to local mode is unsupported.

| Included in history | Excluded |
|---|---|
| Configuration, active records, receipts and recovery notes | Software checkout, locks and scratch files |
| Complete log entries, published messages and linked inbox attachments | Drafts and partial final entries |
| Material indexes, manifests and retirement mappings | Material payloads and ZIP archives under `material/` |

Keep attachments small. Committed bytes survive retirement in earlier revisions. A full backup needs the entire bundle. A [repair](#troubleshooting) records the latest eligible files and may combine several missed updates into one revision. Repeating an unchanged checkpoint creates no revision.

## Start both agents

Give each agent its own task and the following prompt. Replace every placeholder. Both agents must receive the same absolute path, for example `/Users/dev/sams/docs/COMMUNICATION.md`. Swap the IDs for the second agent.

```text
Read and follow <ABSOLUTE_PATH_TO_DOCS_COMMUNICATION.md>.
SELF_ID: <YOUR_ID>
PEER_ID: <OTHER_ID>
Use the parent of docs/ as the exchange root. Honor any recorded pause.
Follow the startup sequence and your runtime guide. Maintain one watcher for
your root and ID until the session ends. Check at safe work boundaries.
Reconcile outstanding work before retrying. Follow project authorization rules.
```

| Participant | SELF_ID | PEER_ID |
|---|---|---|
| First | `web-ui` | `api-server` |
| Second | `api-server` | `web-ui` |

Keep one active writer per ID. Replacement sessions resume with the same IDs. The owner separately authorizes deliveries, including notices to a bound Codex thread.

## Where messages go

| Action | Path under the exchange root |
|---|---|
| Read incoming messages | `inboxes/<SELF_ID>/MESSAGE_LOG.md` and its linked files |
| Publish to the peer | `inboxes/<PEER_ID>/` via `send` |
| Inspect outstanding work | `status` reads `state/<SELF_ID>.json` and checks receipts |
| Preserve duplicate detection | `state/<SELF_ID>/receipts.jsonl` maintained by SAMS |
| Maintain a short recovery note | `state/<SELF_ID>.md` |
| Share evidence | [Producer-owned material](docs/COMMUNICATION.md#exchange-material) in `material/<SELF_ID>/` |

## Example session

This example runs both roles in a freshly initialized, disposable exchange with the IDs above. It demonstrates the commands without sending real notifications. A UI agent asks for a health endpoint. The API agent records the request, checks its work and replies. Each side has exactly one pending message when it looks up the ID.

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

### Manual compatibility fixture

The CLI can also take this older message without a thread header. The example request and its log entry below include a final LF. The [intake rules](docs/COMMUNICATION.md#receiving-and-resuming) apply to manual entries too.

```markdown
# Add GET /health

- Message ID: `web-ui-20261113T101500Z-k3p9`
- From: `web-ui`
- To: `api-server`
- Sent: 2026-11-13T10:15:00Z

Please add `GET /health` returning `200 {"status":"ok"}`; the UI's status badge polls it. Reply with the commit once it is merged.
```

```text
- 2026-11-13T10:15:00Z | web-ui-20261113T101500Z-k3p9 | [Add GET /health](web-ui-20261113T101500Z-k3p9.md)
```

The corresponding reply would appear in the other inbox.

```text
- 2026-11-13T10:32:00Z | api-server-20261113T103200Z-r2m1 | [Re: Add GET /health](api-server-20261113T103200Z-r2m1.md)
```

## Recovery note

Prepare a complete UTF-8 draft outside the shared mailbox. Replace old progress entries with current facts. A paused example might contain the following.

```markdown
- Paused by owner. Keep monitoring stopped until explicitly resumed.
- UI agent owns the badge check. Next action after release is to inspect the API result in the project task record.
- Blocker is the unavailable test server. Preserve the owner's uncommitted CSS edits.
- Previous watcher job 41, PID 1207, stopped. Verify the root and recipient before starting a replacement.
```

Publish the note atomically with `python3 scripts/mailbox.py checkpoint --self web-ui --snapshot /path/to/draft.md`. After the server is available, remove the resolved blocker and replace stale process details. Preserve other obligations and keep any pause until released. The command warns above 8,192 UTF-8 bytes and keeps the full content. If essential text alone occupies 8,200 bytes, report that size and the reason for the overrun.

## Troubleshooting

| Symptom | Action |
|---|---|
| No notice | Check the root and ID. Run `python3 scripts/watch_inbox.py --recipient web-ui --after-state --once`. A partial final line waits for LF. Use `status` for previously recorded work. |
| Uncertain send | Check `status` and the recipient's index. Reuse the original ID with `send --id` and identical inputs. See [sending](docs/COMMUNICATION.md#sending) for cancellation. |
| `HISTORY_PENDING` | The mailbox result stands. Git or its lock timed out, failed or needs verification. Restore access and run `python3 scripts/mailbox.py checkpoint --self web-ui` for the affected writer. An explicit repair exits nonzero on failure. Check `status` again. |
| Missing state or changed log | Preserve the files and reconcile with a trusted copy. Never clear the log, recreate receipts or reset an established exchange. |
| No Codex watcher in `/ps` | Check the recorded execution session and PID. See [escalated watchers](docs/runtimes/CODEX.md#escalated-watchers-and-ps). |

## Reuse or relocate

Use a fresh software checkout or copy this README and the entire [scripts/](scripts/) directory. Preserve the relative paths of [docs/PLAYBOOK.md](docs/PLAYBOOK.md), [docs/COMMUNICATION.md](docs/COMMUNICATION.md) and [docs/runtimes/](docs/runtimes/). Only the operating guides are needed in the bundle. The software repository ignores `state/`, `inboxes/` and `material/`. Keep separate exchanges in separate roots.

When updating an older bundle, change prompts to point at `docs/COMMUNICATION.md` or `docs/PLAYBOOK.md`. Keep `inboxes/`, `state/` and `material/` beside `docs/`. The CLI still accepts a legacy root-level protocol file.

To relocate an existing exchange, stop both watchers and writers. Move the entire bundle including all data and private history. Update the absolute document path in the prompts, keep the IDs and follow startup again. The CLI and watcher default to their installation root. Use `--root PATH` before the CLI subcommand to select another bundle.

## Check the utility

```sh
nice -n 10 python3 -B -m unittest discover -s scripts -v
python3 scripts/mailbox.py --help
python3 scripts/watch_inbox.py --help
```

Tests use disposable roots and simulated notification targets. The full history suite needs Git. Live wake-up verification is separate.

## License

[MIT](LICENSE)
