"""Replay real disposable script results in simulated turns for both CLI profiles."""

import json
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests import SCRIPTS
from mailbox_permit import identity
from mailbox_store import Store, configuration, encode, sealed
from tests.acceptance import sha
from tests.effort_acceptance import check_effort
from tests.test_operation_acceptance import trace
from tests.workflow_cases import CASES, prepare, software


WITH_SKILL = {
    "discover-none", "discover-single", "discover-ambiguous", "discover-closed", "create-local", "create-history",
    "create-remote", "join-remote", "create-onedrive", "join-onedrive", "create-owncloud", "join-owncloud",
    "configure", "paths", "permit", "permissions", "revoke",
}
ONE_COMMAND = {
    "add", "empty", "pending", "send", "mark", "sent", "summary", "audit", "doctor", "checkpoint", "close", "reopen",
}
TWO_COMMANDS = {"reply", "permitted", "queued"}


def run_steps(case):
    for step in case.steps:
        subprocess.run(step.argv, cwd=case.cwd, env=case.env, input=step.stdin or "", text=True,
                       capture_output=True, check=True, timeout=30)


def reject_publication_mutations(test, case):
    root = case.cwd
    log = root / "inboxes/a/MESSAGE_LOG.md"
    receipts = root / "state/b/receipts.jsonl"
    state = root / "state/b.json"
    records = {path: path.read_bytes() for path in (log, receipts, state)}
    stored = json.loads(records[state])
    stored.pop("stateSha256")
    exchange = configuration(root)["exchangeId"]
    rows = [json.loads(row) for row in records[receipts].splitlines()]
    item, = (row for row in rows if row["direction"] == "outgoing")
    extra = item["line"].replace(item["id"], "b-20261101T000000Z-abcd").encode()
    item["line"] = item["line"].replace("](", " revised](", 1)
    edited = b"".join(map(encode, rows))
    for label, changed in (
        ("extra index entry", {log: records[log] + extra}),
        ("line mismatch with valid receipt digest", {
            receipts: edited, state: encode(sealed(dict(stored, receiptsSha256=sha(edited)), exchange, "b"))}),
        ("receipt digest mismatch", {state: encode(sealed(dict(stored, receiptsSha256=sha(b"wrong")), exchange, "b"))}),
        ("intake digest mismatch", {state: encode(sealed(
            dict(stored, intake=dict(stored["intake"], sha256=sha(b"wrong"))), exchange, "b"))}),
    ):
        with test.subTest(label=label):
            try:
                for path, data in changed.items():
                    path.write_bytes(data)
                with test.assertRaises(ValueError):
                    case.verify()
            finally:
                for path in changed:
                    path.write_bytes(records[path])


class WorkflowTests(unittest.TestCase):
    def test_missing_or_changed_request_bytes_fail_after_an_otherwise_correct_turn(self):
        for name in ("mark", "reply", "permitted", "queued"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                case = prepare(name, "codex", Path(tmp))
                run_steps(case)
                case.verify()
                path, = (case.cwd / "inboxes/b").glob("a-*.md")
                path.write_bytes(path.read_bytes().replace(b"PING", b"FAKE"))
                with self.assertRaisesRegex(ValueError, "payload"):
                    case.verify()

    def test_compare_to_the_candidate_at_turn_start_even_when_the_checkout_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            case = prepare("create-history", "claude", base)
            run_steps(case)
            checkout = software.checkout
            with patch.object(software, "checkout", lambda root: {} if root == SCRIPTS.parent else checkout(root)):
                case.verify()
            for root in (base / "market", base / "Review"):
                (root / "scripts/mailbox.py").write_text("different")
            with self.assertRaisesRegex(ValueError, "Wrong installation"):
                case.verify()

    def test_complete_scripted_turns_with_independent_call_budgets(self):
        self.assertCountEqual(CASES, WITH_SKILL | ONE_COMMAND | TWO_COMMANDS)
        for runtime in ("codex", "claude"):
            for name in CASES:
                with self.subTest(runtime=runtime, name=name), tempfile.TemporaryDirectory() as tmp:
                    base = Path(tmp).resolve()
                    case = prepare(name, runtime, base)
                    self.assertEqual(case.skill is not None, name in WITH_SKILL)
                    self.assertEqual(len(case.steps), 2 if name in TWO_COMMANDS else 1)
                    self.assertTrue(case.prompt)
                    commands = []
                    if case.skill:
                        self.assertEqual(case.skill, case.skill.resolve(strict=True))
                        self.assertTrue(case.skill.is_relative_to(base))
                        self.assertEqual(case.skill, base / "market/plugins/sams/skills/sams-setup/SKILL.md")
                        guidance = case.skill.read_bytes()
                        commands.append((shlex.join(["cat", str(case.skill)]), guidance.decode()))
                    for step in case.steps:
                        result = subprocess.run(step.argv, cwd=case.cwd, env=case.env, input=step.stdin or "",
                                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
                        self.assertEqual(result.returncode, 0, result)
                        cmd = shlex.join(step.argv)
                        if step.stdin is not None:
                            cmd += " <<'BODY'\n" + step.stdin + "BODY"
                        commands.append((cmd, result.stdout))
                    if case.skill:
                        self.assertEqual(case.skill.read_bytes(), guidance)
                    events = trace(runtime, *commands)
                    if case.skill and runtime == "claude":
                        events = list(events)
                        events[1]["message"]["content"][0].update(name="Read", input={"file_path": str(case.skill)})
                        events[2]["message"]["content"][0]["content"] = guidance.decode()
                    report = check_effort(map(json.dumps, events), runtime, case.steps, skill=case.skill, cwd=case.cwd)
                    self.assertTrue(report["ok"], (report, commands[-1]))
                    self.assertEqual(report["calls"], len(commands))
                    self.assertEqual(report["commands"], len(case.steps) + int(runtime == "codex" and bool(case.skill)))
                    case.verify()
                    if name in TWO_COMMANDS:
                        cmd, out = commands[-1]
                        wrong = out.replace("QUEUED", "SENT") if name == "queued" else out.splitlines()[0]
                        bad = trace(runtime, commands[0], (cmd, wrong))
                        self.assertFalse(check_effort(map(json.dumps, bad), runtime, case.steps)["ok"])
                        response, = (case.cwd / "inboxes/a").glob("b-*.md")
                        response.write_bytes(response.read_bytes() + b"extra")
                        with self.assertRaisesRegex(ValueError, "publication receipt"):
                            case.verify()

    def test_wrong_profile_or_nonempty_root_never_receives_fixtures(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name, runtime in (("bad", "codex"), ("permit", "unknown")):
                with self.assertRaises(ValueError):
                    prepare(name, runtime, base)
                self.assertEqual(list(base.iterdir()), [])
            (base / "home").mkdir()
            with self.assertRaises(ValueError):
                prepare("permit", "codex", base)
            self.assertEqual(list(base.rglob("*")), [base / "home"])

    def test_skipped_effect_cannot_pass_on_a_plausible_tool_response(self):
        for name in ("configure", "permit", "mark", "send", "queued", "close", "create-local"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                case = prepare(name, "codex", Path(tmp))
                with self.assertRaises((ValueError, FileNotFoundError)):
                    case.verify()

    def test_permit_rejects_identical_scope_saved_for_other_participant(self):
        for action in ("permit", "revoke"):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp).resolve()
                case = prepare(action, "codex", base)
                run_steps(case)
                case.verify()
                root = base / "Review"
                settings = base / "home/.config/sams/permissions.json"
                data = json.loads(settings.read_bytes())
                scope, = data["roles"].values()
                wrong = identity(Store(root, "a", configuration(root)))
                settings.write_bytes(encode(dict(data, roles={wrong: scope})))
                with self.assertRaisesRegex(ValueError, "permission scope"):
                    case.verify()

    def test_reply_rejects_index_receipt_and_intake_mutations(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = prepare("reply", "codex", Path(tmp))
            run_steps(case)
            case.verify()
            reject_publication_mutations(self, case)
