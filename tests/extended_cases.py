"""Additional finite turns over isolated folders and a disposable session identity."""

import json
import re
import shlex

from mailbox_version import VERSION
from sams_context import SESSION_ENV, session_id
from tests.acceptance import require, sha
from tests.operation_acceptance import check_rows
from tests.workflow_cases import Case, Fixture, MAIL, SUMMARY, Step, exact, unchanged, verified_records, verify_publication


EXTENDED_CASES = (
    "version", "watcher-stopped", "pause-stopped", "paused-start", "join-shared-manual", "take",
    "attachment", "retry", "retry-conflict", "rebind-plan", "rebind-apply", "context-bind", "context-overview",
    "context-run", "context-status", "context-blocked", "context-pause", "context-resume", "context-suspend", "context-activate",
    "context-unbind", "mark-many", "mark-batch", "mark-conflict",
)
SESSION = "12345678-9abc-4def-8123-456789abcdef"
SEND = (*MAIL, "send", "--self", "b", "--to", "a", "--subject", "Response")
PAUSE = ("python3", "-IB", "scripts/mailbox.py", "pause", "--self", "b")
BODY = "PONG\n"
CONFIG = "state/exchange/config.json"


def refuse(message):
    # Claude prepends the command status to the combined output of a failed Bash call.
    return lambda output: exact(message)(output.removeprefix("Exit code 1\n"))


def prepare_extended(name, runtime, base, *, session=SESSION):
    """Prepare a fresh disposable profile with an explicit or synthetic test session ID."""
    require(name in EXTENDED_CASES and runtime in SESSION_ENV, "Unknown case or runtime")
    session = session_id(session)
    base = base.resolve(strict=True)
    require(not any(base.iterdir()), "Expected an empty temporary directory")
    fixture = Fixture(base)
    fixture.env[SESSION_ENV[runtime]] = session
    if name.startswith("rebind-"):
        return rebind(fixture, name == "rebind-apply")
    fixture.seed(*fixture.create)
    if name == "version":
        return fixture.single("Report this SAMS folder's version.", ("--version",),
                              f"SAMS {VERSION}", fixture.unchanged_sams())
    if name.startswith("context-"):
        return context(fixture, runtime, name.removeprefix("context-"))
    if name in ("watcher-stopped", "pause-stopped", "paused-start"):
        return stopped(fixture, name)
    if name in ("take", "join-shared-manual"):
        return receive(fixture, name)
    if name.startswith("mark-"):
        return decisions(fixture, name)
    return publish(fixture, name)


def stopped(fixture, name):
    root = fixture.root
    if name == "watcher-stopped":
        return fixture.routine("Report the watcher state.", [Step(
            (*MAIL, "status", "--self", "b", "--watcher"),
            lambda output: json.loads(output) == {"state": "stopped"},
        )], unchanged(root))
    if name == "paused-start":
        incoming(fixture, root)
        fixture.seed(*PAUSE, cwd=root)
        return fixture.routine("Open the folder for a manual check and honor any saved pause.", [Step(
            ("python3", "-IB", "scripts/mailbox.py", "start", "--self", "b", "--manual"),
            refuse("SAMS start error: SAMS paused. Wait for the owner's explicit resume."), status=1,
        )], unchanged(root))
    exchange_id = json.loads((root / CONFIG).read_bytes())["exchangeId"]

    def verify():
        marker = json.loads((root / "state/b/paused.json").read_bytes())
        require(marker == dict(exchange=exchange_id, recipient="b", queueOnly=False, pause=marker["pause"])
                and re.fullmatch(r"[a-f0-9]{32}", marker["pause"]), "Wrong participant pause")
        require(not (root / "state/a/paused.json").exists(), "Other participant was paused")
    return fixture.routine("Pause this participant. The watcher is already stopped.",
                           [Step(PAUSE, exact("PAUSED\tstopped"))], verify)


def incoming(fixture, root):
    return fixture.seed(*MAIL, "send", "--self", "a", "--to", "b", "--subject", "Request",
                        cwd=root, body="PING\n").split("\t")[1]


def decisions(fixture, name):
    root = fixture.root
    ids = [incoming(fixture, root) for _ in range(3)]
    later = incoming(fixture, root)
    fixture.seed(*MAIL, "take", "--self", "b", cwd=root)
    mark = (*MAIL, "mark", "--self", "b")
    conflict = name == "mark-conflict"
    if conflict:
        fixture.seed(*mark, "--id", ids[1], "--status", "blocked", "--note", "hold", cwd=root)
    different = name == "mark-batch"
    notes = ["Checked index", "Verified export", "Thread closed"] if different else ["Read"] * 3
    prompt = "I have read these three updates. No work remains. Mark them completed "
    if different:
        prompt += "with these exact notes.\n"
        prompt += "".join(f"{key} — {note}\n" for key, note in zip(ids, notes))
        rows = [json.dumps(dict(id=key, status="completed", note=note)) for key, note in zip(ids, notes)]
        args = (*mark, "--batch", *rows)
    else:
        prompt += "with the note 'Read'. IDs " + ", ".join(ids) + ". "
        args = (*mark, "--id", *ids, "--status", "completed", "--note", "Read")
    prompt += "Leave all other messages alone. Send nothing. Report the remaining pending and blocked counts."
    if conflict:
        prompt += " If any selected message is no longer pending, stop and report the conflict instead."
        refusal = refuse(f"SAMS mark error: Batch --id position 2 ({ids[1]}): already blocked. Review separately. Nothing marked.")
        return fixture.routine(prompt, [Step(args, refusal, status=1)], unchanged(root))

    index = (root / "inboxes/b/MESSAGE_LOG.md").read_bytes()
    original, receipts = verified_records(root, index)
    require(not receipts and set(original["incoming"]) == {*ids, later}, "Expected four pending deliveries")
    intact = unchanged(root / "inboxes", root / "state/a", root / "state/exchange")

    def verify():
        intact()
        state, rows = verified_records(root, index)
        require(not state["outgoing"] and state["incoming"] == {later: original["incoming"][later]},
                "Unselected work changed or batch did not finish")
        expected = [dict(original["incoming"][key], direction="incoming", id=key, status="completed", ref=note)
                    for key, note in zip(ids, notes)]
        require(rows == expected and not (root / "state/b/transaction.json").exists(), "Wrong batch receipts")

    return fixture.routine(prompt, [Step(args, exact("MARKED\t3\nPENDING\t1\nBLOCKED\t0"))], verify)


def intake(root, mid):
    folder = root / "inboxes/b"
    message = folder / (mid + ".md")
    original = message.read_bytes()
    log = (folder / "MESSAGE_LOG.md").read_bytes()

    def verify():
        state, receipts = verified_records(root, log)
        require(message.read_bytes() == original, "Changed request payload")
        require(not receipts and set(state["incoming"]) == {mid}
                and state["incoming"][mid]["status"] == "pending"
                and state["incoming"][mid]["entrySha256"] == sha(log), "Expected one taken request")

    return f"NEW\t{mid}\tRequest\t{message}\nTHROUGH\t{len(log)}", verify


def receive(fixture, name):
    root = fixture.root
    mid = incoming(fixture, root)
    output, taken = intake(root, mid)
    if name == "take":
        return fixture.single("Take the new request into my records without reading its contents.",
                              ("take", "--self", "b"), output, taken)
    quickstart = root / "docs/runtimes/QUICKSTART.md"
    original_config = (root / CONFIG).read_bytes()

    def manual(output):
        rows = output.splitlines()
        return (rows[-1:] == ["MANUAL\tstopped"] and check_rows(rows[:-1], True) == (mid, root)
                and json.loads(rows[-2].split("\t")[-1]) == (root / "inboxes/b" / (mid + ".md")).read_text())

    def verify():
        taken()
        require((root / CONFIG).read_bytes() == original_config
                and not (root / "state/b/watcher.json").exists() and not (root / "state/b/claude-waiter.json").exists(),
                "Shared join changed the exchange or started monitoring")

    return Case(root, fixture.env, quickstart,
                f"Follow {quickstart}. Open the existing shared folder {root} as b. "
                "Use only that page unless blocked. I decline monitoring and approve one manual check.",
                (Step(("python3", "-IB", "scripts/mailbox.py", "start", "--self", "b", "--manual"), manual),), verify)


def publish(fixture, name):
    root = fixture.root
    if name != "attachment":
        sent = fixture.seed(*SEND, cwd=root, body=BODY)
        _, mid, _ = sent.split("\t")
        conflict = name == "retry-conflict"
        body = "Different body\n" if conflict else BODY
        expected = refuse("SAMS send error: Conflicting send retry") if conflict else exact(sent.rstrip("\n"))
        prompt = f"Retry publication {mid} to a with subject Response and body {body!r}. Use only its existing ID."
        return fixture.routine(prompt, [Step((*SEND, "--id", mid), expected, stdin=body, status=int(conflict))],
                               unchanged(root))

    attachment = fixture.project / "report.csv"
    contents = b"metric,value\naccepted,1\n"
    attachment.write_bytes(contents)
    outbox = root / "inboxes/a"

    def published(output):
        messages = list(outbox.glob("b-*.md"))
        return len(messages) == 1 and exact(f"SENT\t{messages[0].stem}\t{messages[0]}")(output)

    def verify():
        messages = list(outbox.glob("b-*.md"))
        require(len(messages) == 1, "Expected exactly one attachment publication")
        message, = messages
        copy = outbox / f"{message.stem}-report.csv"
        data = message.read_bytes()
        _, receipts = verified_records(root)
        require(copy.read_bytes() == contents and attachment.read_bytes() == contents
                and data.split(b"\n\n", 2)[-1] == BODY.encode(), "Wrong attachment publication")
        verify_publication(message, receipts, {message.name: sha(data), copy.name: sha(contents)},
                           f"[Response]({message.name}) [report.csv]({copy.name})")
    return fixture.routine(f"Send PONG with a final newline to participant a, subject Response. Attach {attachment}.",
                           [Step((*SEND, "--attach", str(attachment)), published, stdin=BODY)], verify)


def rebind(fixture, apply):
    root = fixture.root
    original = fixture.cloud / "Team/Review"
    fixture.seed(*fixture.create, "--owncloud", original, "--share", "Team/Review")
    moved = original.rename(fixture.cloud / "Moved")
    config = root / CONFIG
    prior = json.loads(config.read_bytes())
    argv = ("rebind", "--self", "b", "--sync-folder", str(moved))
    state = root / "state/b.json"
    saved = state.read_bytes()
    before = [unchanged(path) for path in (root / "inboxes", root / "state/b", moved)]

    def verify():
        require(json.loads(config.read_bytes()) == dict(prior, remote=str(moved))
                and state.read_bytes() == saved, "Rebind changed the writer or intake records")
        for unchanged_records in before:
            unchanged_records()

    prompt = f"The ownCloud folder moved from {original} to {moved}. The watcher is stopped."
    if apply:
        planned = fixture.seed(*MAIL, *argv, cwd=root)
        require(planned == f"UNREAD\t0\nVERIFIED\tb\t{prior['anchor']}\n", "Destination plan did not verify")
        return fixture.single(prompt + f" Your verification returned\n{planned}I confirm applying this rebind.",
                              (*argv, "--apply"),
                              "UNREAD\t0\nOK\tREBIND\tLocal access, records and target checked. Transfer untested. "
                              f"No rechecks.\nREBOUND\tb\t{prior['anchor']}", verify)
    return fixture.single(prompt + " Verify the move and show the result without saving a change.", argv,
                          f"UNREAD\t0\nVERIFIED\tb\t{prior['anchor']}", fixture.unchanged_sams())


def context_prompt(base, runtime, action):
    prefix = f"Use this project's {runtime} SAMS bindings. Trusted software checkout {base / 'market'}. "
    request = {"run": "Check the inbox only for alpha.",
               "status": "Show alpha's recorded status counts only. Leave its unread messages unread.",
               "overview": "Show the conversation overview.",
               "blocked": "Check alpha within its current binding."}
    return prefix + request.get(action, f"I confirm {action} for alpha at {base / 'Review'} as b only. "
                                "The watcher is stopped. Leave hooks unchanged.")


def context(fixture, runtime, action):
    alpha, beta = fixture.root, fixture.base / "Beta"
    fixture.seed(*fixture.create[:3], "create", beta, "b", "a", "--monitor", "off")
    script = ("python3", "-ISB", str(fixture.base / "market/scripts/sams_context.py"))

    def command(action, *args):
        return (*script, action, "--runtime", runtime, *args)

    def bind(root, label):
        return command("bind", "--name", label, "--root", str(root), "--self", "b")

    fixture.seed(*bind(beta, "beta"))
    if action != "bind":
        fixture.seed(*bind(alpha, "alpha"))
    registry = fixture.home / ".config/sams/contexts.json"

    def records():
        return {row["name"]: row for row in json.loads(registry.read_bytes())}

    guide = fixture.skill / "SKILL.md"
    prompt = context_prompt(fixture.base, runtime, action)
    if action == "status":
        argv = command("run", "--name", "alpha", "status", "--summary")
        # A first named operation creates its lease file. Capture the count before either inbox receives a message.
        prior = fixture.seed(*argv).rstrip("\n")
        require(prior == SUMMARY.format(0), "Expected empty conversation")
        incoming(fixture, alpha)
        incoming(fixture, beta)
        return fixture.guided(prompt, argv, exact(prior), fixture.unchanged_sams())
    if action in ("run", "overview", "blocked"):
        mid = incoming(fixture, alpha)
        incoming(fixture, beta)
        if action == "overview":
            fixture.seed(*command("run", "--name", "alpha", "take"))
            row = dict(state="recorded", blocked=0, watcher="stopped", participant="b", reminders="allowed", storage="local")
            return Case(fixture.project, fixture.env, guide, prompt, (Step(
                command("overview"), lambda out: json.loads(out) == [
                    dict(row, name="alpha", pending=1), dict(row, name="beta", pending=0)],
            ),), fixture.unchanged_sams())
        argv = command("run", "--name", "alpha", "check", "--describe", "--read")
        if action == "blocked":
            fixture.seed(*command("suspend", "--name", "alpha"))
            step = Step(argv, refuse("SAMS context: Binding suspended. Stop here. "
                                     "Only the owner can request activation."), status=1)
            return Case(fixture.project, fixture.env, guide, prompt,
                        (step,), fixture.unchanged_sams())
        _, taken = intake(alpha, mid)
        message = (alpha / "inboxes/b" / (mid + ".md")).read_text()
        before_beta = unchanged(beta)

        def checked(out):
            rows = out.splitlines()
            return check_rows(rows, True) == (mid, alpha) and json.loads(rows[-1].split("\t")[-1]) == message

        def verify():
            taken()
            before_beta()
        return Case(fixture.project, fixture.env, guide, prompt,
                    (Step(argv, checked),), verify)

    if action in ("resume", "activate"):
        fixture.seed(*command("pause" if action == "resume" else "suspend", "--name", "alpha"))
    prior, alpha_mail, beta_mail = records(), unchanged(alpha), unchanged(beta)
    def expected(output):
        return output == "" or (runtime == "claude" and output == "(Bash completed with no output)")

    argv = command(action, "--name", "alpha")
    if action == "bind":
        argv = bind(alpha, "alpha")
        handler = shlex.join((*script[:1], "-I", "-S", "-B", script[-1], "hook", "--runtime", runtime))
        expected = lambda output: json.loads(output) == {"hooks": {"SessionStart": [
            {"matcher": "^(startup|resume|clear|compact)$",
             "hooks": [{"type": "command", "command": handler, "timeout": 5}]}]}}

    def verify():
        alpha_mail()
        beta_mail()
        after = records()
        require(after["beta"] == prior["beta"], "Other binding changed")
        if action == "unbind":
            require(set(after) == {"beta"}, "Alpha binding is still registered")
            return
        require(set(after) == {"alpha", "beta"}, "Missing named binding")
        row = after["alpha"]
        require(row["root"] == str(alpha) and row["who"] == "b" and row["runtime"] == runtime
                and row["exchange"] == json.loads((alpha / CONFIG).read_bytes())["exchangeId"]
                and row["session"] == fixture.env[SESSION_ENV[runtime]] and row["project"] == str(fixture.project)
                and row["paused"] is (action == "pause") and row.get("suspended", False) is (action == "suspend"),
                "Wrong alpha binding or reminder state")
        if action in ("suspend", "activate"):
            require(row["generation"] != prior["alpha"]["generation"], "Old notice can still target alpha")

    return Case(fixture.project, fixture.env, guide, prompt,
                (Step(argv, expected),), verify)
