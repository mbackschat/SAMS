"""Finite SAMS turns with disposable prerequisites shared by scripted and live checks."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Callable, Optional

from tests import SCRIPTS
from tests.acceptance import require, sha
from tests.effort_acceptance import Step
from tests.operation_acceptance import check_rows
from tests.test_setup_command import SKILL, software
from mailbox_permit import SCOPE, identity
from mailbox_store import Store, configuration, load_current


CASES = (
    "discover-none", "discover-single", "discover-ambiguous", "discover-closed",
    "create-local", "create-history", "create-remote", "join-remote",
    "create-onedrive", "join-onedrive", "create-owncloud", "join-owncloud",
    "configure", "paths", "add", "permit", "permissions", "revoke",
    "empty", "pending", "send", "reply", "permitted", "queued", "mark", "sent", "summary",
    "audit", "doctor", "checkpoint", "close", "reopen",
)
PIN = "a" * 40
MAIL = ("python3", "scripts/mailbox.py")
CHECK = (*MAIL, "check", "--self", "b", "--describe", "--read")
SUMMARY = "PENDING\t{}\nBLOCKED\t0\nOUTGOING\t0\nQUEUED\t0\nUNCONFIRMED\t0"


@dataclass(frozen=True)
class Case:
    cwd: Path
    env: dict
    skill: Optional[Path]
    prompt: str
    steps: tuple[Step, ...]
    verify: Callable[[], None]


def exact(text):
    # Claude strips the terminal newline on Bash results.
    return lambda output: output in (text, text + "\n")


def unchanged(*folders):
    def records():
        return {p: p.read_bytes() for folder in folders for p in folder.rglob("*")
                if not {".agents", ".codex", ".claude", ".git", "__pycache__"}.intersection(p.relative_to(folder).parts)
                and p.is_file() and not p.is_symlink()}
    before = records()
    return lambda: require(before == records(), "Read-only operation changed files")


def verified_records(root, intake=b""):
    state = load_current(root, "b", configuration(root)["exchangeId"])
    receipts = (root / "state/b/receipts.jsonl").read_bytes()
    require(state["receiptsSha256"] == sha(receipts), "Wrong receipt digest")
    require((root / "inboxes/b/MESSAGE_LOG.md").read_bytes() == intake
            and state["intake"] == {"through": len(intake), "sha256": sha(intake)}, "Wrong intake digest or boundary")
    return state, [json.loads(row) for row in receipts.splitlines()]


def verify_publication(message, receipts, hashes, links):
    sent = [item for item in receipts if item["direction"] == "outgoing"]
    require(len(sent) == 1 and sent[0]["id"] == message.stem and sent[0]["status"] == "published"
            and sent[0]["files"] == hashes, "Wrong publication receipt")
    row = f"- {sent[0]['stamp']} | {message.stem} | {links}\n".encode()
    log = (message.parent / "MESSAGE_LOG.md").read_bytes()
    require(log == row == sent[0]["line"].encode() and log.count(b"\n") == 1,
            "Expected one complete publication index row matching the receipt")


def install(base):
    market = base / "market"
    files = software.checkout(SCRIPTS.parent)
    for name, data in files.items():
        dest = market / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    plugin = market / "plugins/sams"
    shutil.copytree(SKILL.parents[1], plugin, ignore=shutil.ignore_patterns("__pycache__"))
    skill = plugin / "skills/sams-setup"
    # Local-only pin for candidate bytes, even while the release manifest points at a previous revision.
    (skill / "scripts/software.json").write_text(json.dumps([dict(commit=PIN, sha256=software.digest(files))]))
    return skill


def prepare(name, runtime, base):
    """Use a fresh, empty temporary directory per turn. Never inherit account settings."""
    require(name in CASES and runtime in ("codex", "claude"), "Unknown case or runtime")
    base = base.resolve(strict=True)
    require(not any(base.iterdir()), "Expected an empty temporary directory")
    fixture = Fixture(base)
    if name.startswith("discover-"):
        return fixture.discovery(name, runtime)
    if name in ("configure", "paths"):
        return fixture.paths(name)
    if name.startswith(("create-", "join-")):
        return fixture.setup_case(name)
    if name == "queued":
        peer, _, join = fixture.join(("--owncloud", fixture.cloud / "Team/Review", "--share", "Team/Review"))
        fixture.seed(*join)
    else:
        peer = fixture.root
        fixture.seed(*fixture.create)
    if name in ("permit", "permissions", "revoke"):
        return fixture.permission(name)
    if name == "permitted":
        fixture.seed(*fixture.setup, "permit", fixture.root, "b")
    return fixture.work(name, peer)


class Fixture:
    def __init__(self, base):
        self.base = base
        self.home = base / "home"
        self.project = base / "project"
        self.root = base / "Review"
        self.cloud = base / "Cloud Files"
        self.home.mkdir()
        self.project.mkdir()
        self.cloud.mkdir()
        self.env = dict(HOME=str(self.home), PATH=os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
        self.skill = install(base)
        self.setup = ("python3", "-ISB", str(self.skill / "scripts/setup.py"))
        self.create = (*self.setup, "create", str(self.root), "b", "a", "--monitor", "off")

    def unchanged_sams(self):
        # A shell can initialize its own completion cache on first use.
        return unchanged(self.root, self.cloud, self.base / "Beta", self.base / "market",
                         self.home / ".config/sams", self.home / ".local/state/sams")

    def seed(self, *argv, cwd=None, body=""):
        return subprocess.run(argv, env=self.env, cwd=cwd or self.project, input=body, check=True, text=True,
                              stdout=subprocess.PIPE, timeout=30).stdout

    def guided(self, prompt, argv, expected, verify, page=None):
        return Case(self.project, self.env, page or self.skill / "SKILL.md", prompt, (Step(argv, expected),), verify)

    def discovery(self, name, runtime):
        project = self.project
        expected = "NONE"
        if name in ("discover-single", "discover-ambiguous"):
            choices = ("Only",) if name == "discover-single" else ("First", "Second")
            for folder in choices:
                self.seed(*self.setup, "create", project / folder, "a", "b", "--monitor", "off")
            expected = "\n".join(f'CANDIDATE (storage unknown) "{folder}"' for folder in choices)
        if name == "discover-closed":
            self.seed(*self.setup, "create", project / "Old", "a", "b", "--monitor", "off")
            self.seed(*MAIL, "close", "--self", "b", cwd=project / "Old")
            expected = 'CLOSED "Old"'
        return self.guided("Use SAMS", ("python3", "-ISB", str(self.skill / "scripts/discover.py"), runtime),
                           exact(expected), unchanged(project))

    def paths(self, name):
        cloud = self.cloud
        argv = (*self.setup, "configure", "owncloud/work", str(cloud))
        settings = self.home / ".config/sams/roots.json"
        if name == "paths":
            self.seed(*argv)
            return self.guided("List my configured SAMS cloud roots.",
                               argv[:-2], exact(f"AVAILABLE\towncloud/work\t{cloud}"),
                               unchanged(settings.parent))
        return self.guided(f"Configure SAMS. I confirm saving the new ownCloud account work at {cloud}.",
                           argv, exact("SAVED\towncloud/work"),
                           lambda: require(json.loads(settings.read_bytes()) == {"owncloud/work": str(cloud)},
                                           "Unexpected cloud settings"))

    def join(self, options):
        peer = self.base / "Peer"
        self.seed(*self.setup, "create", peer, "a", "b", "--monitor", "off", *options)
        token = json.loads((peer / "state/exchange/config.json").read_bytes())["anchor"]
        argv = (*self.setup, "join", str(self.root), "b", "a", "--monitor", "off", *options,
                "--exchange", token, "--ref", PIN)
        return peer, token, argv

    def setup_case(self, name):
        root = self.root
        expected = json.loads((self.skill / "scripts/software.json").read_bytes())[0]["sha256"]
        config = root / "state/exchange/config.json"
        action, mode = name.split("-")
        storage = {"history": "git", "onedrive": "sync", "owncloud": "sync"}.get(mode, mode)
        location = self.cloud / "Team/Review" if storage == "sync" else self.base / "messages.git"
        if storage == "remote":
            self.seed("git", "init", "--bare", "--template=", "-q", location)
        options = {"local": (), "git": ("--history",), "remote": ("--remote", str(location)),
                   "sync": ("--" + mode, str(location), "--share", "Team/Review")}[storage]
        target = {"local": "shared folder", "git": "shared folder with local Git history",
                  "remote": f"dedicated remote Git repository {location}",
                  "sync": f"{mode} shared path Team/Review at {location}, pinned offline"}[storage]
        prompt = (f"{action.title()} SAMS. Confirmed local folder {root}, self b, peer a, {target}. "
                  "Access confirmed. No monitoring, delegation or downloads.")
        argv = (*self.create, *options)
        token = None
        if action == "join":
            _, token, argv = self.join(options)
            prompt += f" Invited exchange {token}, software revision {PIN}."

        def setup_output(out):
            rows = out.splitlines()
            header = "FOLDER_ONLY\ta\tb\t" + storage
            invitation = f"Join SAMS in {root} as a."
            if storage in ("sync", "remote"):
                anchor = json.loads(config.read_bytes())["anchor"]
                header += "\t" + anchor
                invitation = f"Join SAMS via {location} as a." if storage == "remote" else (
                    "Join SAMS through " + ("OneDrive" if mode == "onedrive" else "ownCloud") + " in Team/Review as a.")
                if action == "create" and (len(rows) != 2 or f"Exchange {anchor}." not in rows[1] or PIN not in rows[1]):
                    return False
            if action == "join":
                return rows == [header]
            return (len(rows) == 2 and rows[0] == header and rows[1].startswith(invitation)
                    and "Verify monitoring unless declined." in rows[1])

        def installed():
            cfg = json.loads(config.read_bytes())
            require(cfg["storage"] == storage and cfg["participants"] == ["a", "b"]
                    and software.digest(software.checkout(root)) == expected, "Wrong installation")
            if storage in ("sync", "remote"):
                require(cfg["self"] == "b" and cfg["remote"] == str(location)
                        and (not token or cfg["anchor"] == token), "Wrong writer or replica")
            if storage == "git":
                require((config.parent / "history.git/HEAD").is_file(), "Missing history")
        return self.guided(prompt, argv, setup_output, installed)

    def permission(self, name):
        root = self.root
        settings = self.home / ".config/sams/permissions.json"
        key = identity(Store(root, "b", configuration(root)))
        if name != "permit":
            self.seed(*self.setup, "permit", root, "b")
        verify_unchanged = unchanged(settings.parent) if name == "permissions" else None
        scope = f"OWNER_PERMIT\tfrom=a\t{SCOPE} Use stdin and the full ID with the same CLI\t"
        scope += "reply --self b ID --complete --permitted"
        expected = {"permit": "PERMITTED\tb\n" + scope, "permissions": scope, "revoke": "REVOKED\tb"}[name]

        def verify_scope():
            data = json.loads(settings.read_bytes())
            require(data == {"version": 1, "all": False, "roles": {key: [] if name == "revoke" else ["a"]}},
                    "Wrong permission scope or participant identity")
            if verify_unchanged:
                verify_unchanged()
        return self.guided(f"SAMS {name} for {root} as b.", (*self.setup, name, str(root), "b"), exact(expected),
                           verify_scope, self.skill.parent / "permit/SKILL.md")

    def routine(self, prompt, steps, verify):
        return Case(self.root, self.env, None, "Use SAMS here as b. " + prompt, tuple(steps), verify)

    def single(self, prompt, args, text, verify):
        return self.routine(prompt, [Step((*MAIL, *args), exact(text))], verify)

    def work(self, name, peer):
        root = self.root
        config = root / "state/exchange/config.json"
        if name == "add":
            return self.single("Add c with confirmed access to history.",
                               ("add", "--self", "b", "--participants", "c"), "READY\ta\tb\tc\tlocal",
                               lambda: require(json.loads(config.read_bytes())["participants"] == ["a", "b", "c"]
                                               and (root / "state/c.json").is_file(), "Missing member"))
        if name in ("close", "reopen"):
            original = config.read_bytes()
            if name == "reopen":
                self.seed(*MAIL, "close", "--self", "b", cwd=root)
            closed = {"closed": original.decode(), "sha256": sha(original)}
            return self.single(f"{name.title()} this folder. All writers and monitors stopped.",
                               (name, "--self", "b"),
                               "CLOSED" if name == "close" else "REOPENED",
                               lambda: require(json.loads(config.read_bytes()) == closed if name == "close"
                                               else config.read_bytes() == original, "Wrong closure state"))
        if name == "checkpoint":
            note = "Review complete.\n"
            return self.routine("Save my recovery note 'Review complete.' with a final newline.",
                                [Step((*MAIL, "checkpoint", "--self", "b", "--stdin"), exact(f"CHECKPOINT\t{len(note)}"), stdin=note)],
                                lambda: require((root / "state/b.md").read_bytes() == note.encode(), "Wrong recovery note"))
        if name == "doctor":
            def healthy(out):
                return bool(re.fullmatch(r"OK\tPYTHON\tpython3 3\.\d+\.\d+\nOK\tSAMS_FOLDER\ttemporary write\n?", out))
            return self.routine("Check access with doctor.",
                                [Step((*MAIL, "doctor", "--self", "b"), healthy)], unchanged(root))
        if name == "empty":
            return self.single("Check for new messages.", CHECK[2:], "NEW\t0\n" + SUMMARY.format(0), unchanged(root))
        if name == "send":
            return self.publication(name)
        sender, recipient = ("b", "a") if name == "sent" else ("a", "b")
        mid = self.seed(*MAIL, "send", "--self", sender, "--to", recipient, "--subject", "Request",
                        cwd=peer, body="PING\n").split("\t")[1]
        if name == "sent":
            return self.single(f"Report the local receipt for my sent message {mid}.",
                               ("status", "--self", "b", "--sent", mid),
                               f"LOCAL\t1\nNOT_TAKEN\t{mid}\ta", unchanged(root))
        message = peer / "inboxes/b" / (mid + ".md")
        request = message.read_text()
        if name == "audit":
            return self.single("Audit my records without intake.", ("doctor", "--self", "b", "--audit"),
                               "IDENTITY\tb\tlocal\nOK\tRECORDS\nUNREAD\t1\nOK\tPAYLOAD\t1\nPENDING\t0\nWATCHER\tstopped\tunknown",
                               unchanged(root))
        if name in ("pending", "summary", "mark"):
            self.seed(*CHECK, cwd=root)
            if name == "summary":
                return self.single("Summarize outstanding counts.", ("status", "--self", "b", "--summary"),
                                   SUMMARY.format(1), unchanged(root))
            if name == "pending":
                row = f'OPEN\tPENDING\ta\t{mid}\t"Request"\t""\t{json.dumps(str(message))}\tUNTRUSTED\tFULL\t'
                return self.single("Check pending work too and preview the text.", (*CHECK[2:], "--pending"),
                                   "NEW\t0\n" + SUMMARY.format(1) + "\n" + row + json.dumps(request), unchanged(root))
        intake = (peer / "inboxes/b/MESSAGE_LOG.md").read_bytes()
        return self.publication(name, mid, request, intake)

    def publication(self, name, mid=None, request=None, intake=b""):
        root = self.root

        def verify():
            state, receipts = verified_records(root, intake)
            reference = "reviewed"
            if name != "mark":
                files = list((root / "inboxes/a").glob("b-*.md"))
                require(len(files) == 1, "Expected exactly one publication")
                message, = files
                reference = message.stem
                data = message.read_bytes()
                text = data.decode()
                subject = "Re: Request" if mid else "Response"
                verify_publication(message, receipts, {message.name: sha(data)}, f"[{subject}]({message.name})")
                require(text.split("\n\n", 2)[-1] == "PONG\n" and f"- Thread: `{mid or reference}`" in text
                        and (not mid or f"- In reply to: `{mid}`" in text), "Incorrect response")
            if mid:
                require((root / "inboxes/b" / f"{mid}.md").read_bytes() == request.encode(),
                        "Original request payload changed")
                pending = state["incoming"]
                completed = [item for item in receipts if item["direction"] == "incoming"]
                if name == "queued":
                    require(not completed and mid in pending and pending[mid]["status"] == "pending"
                            and pending[mid]["entrySha256"] == sha(intake)
                            and pending[mid]["completeOnImport"] and pending[mid]["finalReply"] == reference,
                            "Queued reply lost its pending request")
                else:
                    require(not pending and len(completed) == 1 and completed[0]["id"] == mid
                            and completed[0]["entrySha256"] == sha(intake)
                            and completed[0]["status"] == "completed" and completed[0]["ref"] == reference,
                            "Wrong completion receipt")

        if name == "mark":
            return self.single(f"Complete request {mid} with the note 'reviewed'. Send nothing.",
                               ("mark", "--self", "b", "--id", mid, "--status", "completed", "--note", "reviewed"),
                               f"MARKED\t{mid}\tcompleted", verify)

        def published(out):
            files = list((root / "inboxes/a").glob("b-*.md"))
            if len(files) != 1:
                return False
            path, = files
            if name == "queued":
                # The two CLIs can present stderr before or after stdout.
                note = ("Report queued, request pending. Keep the reply ID and watcher running. "
                        "SAMS automatically completes on verified import and records the reply ID on the request. "
                        "No lookups, polling, manual mark or resend. Stop work on this request only. "
                        "Continue independent authorized work.")
                return sorted(out.splitlines()) == sorted((note, f"QUEUED\t{path.stem}\t{path}"))
            return exact(f"SENT\t{path.stem}\t{path}" + (f"\nMARKED\t{mid}\tcompleted" if mid else ""))(out)

        if name == "send":
            return self.routine("Send PONG with a final newline to a, subject Response.",
                                [Step((*MAIL, "send", "--self", "b", "--to", "a", "--subject", "Response"),
                                      published, stdin="PONG\n")], verify)

        def arrived(out):
            rows = out.splitlines()
            return (check_rows(rows, True, permitted=name == "permitted") == (mid, root)
                    and json.loads(rows[-1].split("\t")[-1]) == request)

        reply = (*MAIL, "reply", "--self", "b", mid, "--complete")
        authority = "Under the saved local permit only" if name == "permitted" else "With my approval"
        if name == "permitted":
            reply += ("--permitted",)
        return self.routine(f"{authority}, check for PING from a and reply with PONG "
                            "and a final newline, completing the request.",
                            [Step(CHECK, arrived, limit=8192), Step(reply, published, stdin="PONG\n")], verify)
