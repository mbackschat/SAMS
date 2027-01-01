"""Direct messaging among multiple participants on one shared filesystem."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from tests import SCRIPTS
from mailbox_store import Store
from tests.test_mailbox import Exchange, contents


class Team(Exchange):
    roster = ("c", "a", "b")

    def init(self, *args, **kw):
        return self.call("init", "--participants", *self.roster, "--storage", self.storage, *args, **kw)

    def send(self, sender, to="b", *args, **kw):
        result = self.action("send", "--to", to, "--subject", "Request", *args,
                             who=sender, body=b"request", **kw)
        return result.split("\t")[1] if result else None

    def stream(self, sender, to="b"):
        return self.root / "inboxes" / to / sender / "MESSAGE_LOG.md"

    def run_script(self, name, *args, **kwargs):
        script = SCRIPTS / name
        return subprocess.run([sys.executable, "-B", str(script), "--root", str(self.root), *args],
                              capture_output=True, text=True, timeout=15, **kwargs)


class MultiTests(Team):
    def test_batch_across_senders_checks_each_intake_prefix_once_and_keeps_routes(self):
        from mailbox_store import verified_prefix
        first, second, third = self.send("a"), self.send("c"), self.send("a")
        self.action("take")
        later = self.send("c")
        with patch("mailbox_batch.verified_prefix", wraps=verified_prefix) as check:
            out = self.action("mark", "--id", first, second, third, "--status", "completed", "--note", "done")
        self.assertEqual(check.call_count, 2)
        self.assertEqual(out, "MARKED\t3\nPENDING\t0\nBLOCKED\t0\n")
        rows = [json.loads(row) for row in self.receipts.read_bytes().splitlines()]
        self.assertEqual([(r["id"], r["sender"]) for r in rows], [(first, "a"), (second, "c"), (third, "a")])
        self.assertIn(later, self.action("take"))

    def test_descriptions_count_each_sender_independently(self):
        self.send("a")
        self.send("a")
        self.send("c")
        out = self.action("check", "--describe")
        for number, sender in [(1, "a"), (2, "a"), (1, "c")]:
            self.assertIn(f'Message #{number} from {sender} with subject "Request" sent at ', out)
        self.assertNotIn("Message #3", out)

    def test_display_numbers_cannot_address_another_senders_request(self):
        first = self.send("a")
        second = self.send("c")
        out = self.action("check", "--read", "--describe")
        self.assertEqual(out.count("Message #1 from "), 2)
        self.assertIn(first, out)
        self.assertIn(second, out)
        before = contents(self.root)
        for args in (("reply", "1", "--complete"), ("mark", "--id", "#1", "--status", "completed")):
            with self.subTest(command=args[0]):
                self.action(*args, body=b"review", code=1)
                self.assertIn("full message ID", self.err)
                self.assertEqual(contents(self.root), before)
        reply = self.action("reply", second, "--complete", body=b"review")
        self.assertIn("MARKED\t" + second, reply)
        self.assertIn(first, self.action("status"))
        self.assertFalse(self.stream("b", "a").exists())
        self.assertEqual(len(self.stream("b", "c").read_bytes().splitlines()), 1)

    def test_init_preserves_roster_and_routes_are_created_on_first_send(self):
        before = contents(self.root)
        self.assertFalse(any(path.parts[0] == "inboxes" for path in before))
        self.assertIn("READY\ta\tb\tc\tlocal", self.call("init", "--participants", "a", "b", "c"))
        for roster in [("a",), ("a", "b"), ("a", "b", "c", "c"), ("a", "b", "d")]:
            self.call("init", "--participants", *roster, code=1)
        self.send("a", "a", code=1)
        self.send("a", "d", code=1)
        self.send("d", code=1)
        self.action("take")
        self.assertEqual(contents(self.root), before)
        mid = self.send("c")
        self.assertEqual(list((self.root / "inboxes").rglob("MESSAGE_LOG.md")), [self.stream("c")])
        self.assertNotIn(mid, self.action("take", who="a"))
        self.assertIn(mid, self.action("take"))
        self.action("mark", "--id", mid, "--status", "completed")
        self.send("b", "a", "--reply-to", mid, code=1)
        self.send("c", "a", "--id", mid, code=1)
        self.assertFalse(self.stream("b", "a").exists())
        self.assertEqual(self.send("c", "b", "--id", mid), mid)
        reply = self.send("b", "c", "--reply-to", mid)
        message = (self.stream("b", "c").parent / (reply + ".md")).read_text()
        self.assertIn(f"- Thread: `{mid}`", message)
        self.assertIn(reply, self.action("take", who="c"))
        self.assertNotIn(mid, self.action("status"))

    def test_corrupt_stream_prevents_partial_intake_or_reset(self):
        self.send("c")
        self.action("take")
        before = self.record.read_bytes()
        mid = self.send("a")
        log = self.stream("c")
        original = log.read_bytes()
        log.write_bytes(original.replace(b"Request", b"Changed"))
        self.assertEqual(self.action("take", code=1), "")
        self.assertEqual(self.record.read_bytes(), before)
        log.unlink()
        self.action("take", code=1)
        self.send("c", code=1)
        self.init(code=1)
        log.write_bytes(original)
        self.assertIn(mid, self.action("take"))
        self.assertNotIn("NEW", self.action("take"))

    def test_malformed_same_offset_and_wrong_sender_cannot_shadow_valid_id(self):
        for sender in ("a", "c"):
            log = self.stream(sender)
            log.parent.mkdir(parents=True)
            log.write_bytes(b"- bad\n")
        mid = self.send("c")
        with self.stream("a").open("ab") as f:
            f.write(self.stream("c").read_bytes()[6:])
        taken = self.action("take")
        self.assertIn("NEW\t" + mid, taken)
        self.assertIn("offset:a:6", taken)
        for sender in ("a", "c"):
            self.assertIn("offset:" + sender + ":0", taken)
            self.action("mark", "--id", "offset:" + sender + ":0", "--status", "completed")
        self.assertIn("PENDING\t" + mid, self.action("status"))

    def test_partial_sends_recover_independently_per_destination(self):
        def interrupt(path, data):
            with path.open("ab") as f:
                f.write(data[:12])
            raise OSError("interrupted")

        with patch("mailbox_send.append", interrupt):
            self.send("a", code=1)
            self.send("a", "c", code=1)
        rows = [line.split("\t") for line in self.action("status", who="a").splitlines()
                if line.startswith("OUTGOING")]
        ids = {fields[-1]: fields[1] for fields in rows}
        self.assertEqual(set(ids), {"b", "c"})
        self.send("a", "c", "--id", ids["b"], code=1)
        self.action("mark", "--id", ids["c"], "--status", "cancelled", "--ref", "withdrawn", who="a")
        self.assertEqual(self.stream("a", "c").read_bytes(), b"")
        self.assertEqual(self.stream("a").stat().st_size, 12)
        self.send("a", "b", "--id", ids["b"])
        self.assertIn(ids["b"], self.action("take"))
        self.assertNotIn("OUTGOING", self.action("status", who="a"))


class MultiDeliveryTests(Team):
    senders = ("a", "c", "client-1", "client-2", "qa")
    roster = (*senders, "b")

    def test_retry_and_cancellation_cannot_both_win(self):
        settle = Store.settle

        def compete(store, direction, key, item):
            if item["status"] == "published":
                args = ["mark", "--id", key, "--status", "cancelled", "--ref", "withdrawn"]
            else:
                args = ["send", "--id", key, "--to", "b", "--subject", "Request"]
            result = self.run_script("mailbox.py", *args, "--self", "a", input="request")
            self.assertEqual(result.returncode, 1)
            self.assertIn("Busy:", result.stderr)
            settle(store, direction, key, item)

        for cancel in (True, False):
            with patch("mailbox_send.append", side_effect=OSError("interrupted")):
                self.send("a", code=1)
            mid = next(iter(json.loads((self.root / "state/a.json").read_bytes())["outgoing"]))
            with patch.object(Store, "settle", compete):
                if cancel:
                    self.action("mark", "--id", mid, "--status", "cancelled", "--ref", "withdrawn", who="a")
                else:
                    self.assertEqual(self.send("a", "b", "--id", mid), mid)
            if cancel:
                self.send("a", "b", "--id", mid, code=1)
                self.assertNotIn("CHANGE", self.action("check"))
            else:
                self.action("mark", "--id", mid, "--status", "cancelled", "--ref", "withdrawn", who="a", code=1)
                self.assertIn("CHANGE\tNEW\ta\t" + mid, self.action("check"))
                self.assertNotIn("CHANGE", self.action("check"))

    def test_arrival_during_intake_commit_survives_competing_reader(self):
        first = self.send("a")
        save = Store.save
        arrivals = []

        def during_commit(store):
            competing = self.run_script("mailbox.py", "take", "--self", "b")
            self.assertEqual(competing.returncode, 1)
            self.assertIn("Busy:", competing.stderr)
            for sender in ("a", "c"):
                result = self.run_script("mailbox.py", "send", "--self", sender, "--to", "b",
                                         "--subject", "During intake", input="request")
                self.assertEqual(result.returncode, 0, result.stderr)
                arrivals.append(result.stdout.split("\t")[1])
            save(store)

        with patch.object(Store, "save", during_commit):
            self.assertIn("NEW\t" + first, self.action("take"))
        self.assertEqual(len(arrivals), 2)
        following = self.action("take")
        self.assertEqual(following.count("NEW\t"), 2)
        for mid in arrivals:
            self.assertIn("NEW\t" + mid, following)
        self.assertNotIn("NEW", self.action("take"))
        self.assertEqual(self.action("status").count("PENDING\t"), 3)

    def test_simultaneous_senders_share_one_logical_inbox(self):
        def publish(sender):
            return self.run_script("mailbox.py", "send", "--self", sender, "--to", "b",
                                   "--subject", sender, input="hello")

        with ThreadPoolExecutor(len(self.senders)) as pool:
            results = list(pool.map(publish, self.senders))
        for result in results:
            self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(self.action("take").count("NEW\t"), len(self.senders))
        self.assertNotIn("NEW", self.action("take"))
        self.assertEqual(self.action("status").count("PENDING\t"), len(self.senders))
        self.assertEqual(set(json.loads(self.record.read_bytes())["intake"]), set(self.senders))
        if self.storage == "git":
            self.assert_history()

    def assert_history(self):
        repo = self.root / "state/exchange/history.git"
        for sender in self.senders:
            for path in self.stream(sender).parent.iterdir():
                data = subprocess.check_output(["git", "--git-dir", str(repo), "show",
                                                "main:" + path.relative_to(self.root).as_posix()])
                self.assertEqual(data, path.read_bytes())


class MultiHistoryTests(MultiDeliveryTests):
    storage = "git"


class MultiWatcherTests(Team):
    def test_codex_suppresses_only_fully_processed_batches_from_the_same_exchange(self):
        import notify_codex
        self.send("a")
        self.action("take")
        self.send("c")
        counts = {sender: self.stream(sender).stat().st_size for sender in ("a", "c")}
        args = ["--streams", str(self.root / "inboxes/b"), json.dumps(counts), "--exchange-id"]
        exchange = json.loads((self.root / "state/exchange/config.json").read_text())["exchangeId"]
        env = dict(MAILBOX_CODEX_THREAD_ID="01234567-89ab-4cde-8012-3456789abcde")
        with patch.dict(os.environ, env, clear=True), patch.object(notify_codex.subprocess, "run") as queue:
            queue.return_value = subprocess.CompletedProcess([], 0, "queued", "")
            self.assertEqual(notify_codex.main([*args, "another"]), 1)
            queue.assert_not_called()
            self.assertEqual(notify_codex.main([*args, exchange]), 0)
            queue.assert_called_once()
            self.assertIn("NEW\t1", self.action("check"))
            self.assertEqual(notify_codex.main([*args, exchange]), 0)
            queue.assert_called_once()

    def test_notice_stream_revokes_old_check_after_stop_or_replacement(self):
        import select
        self.send("a")
        previous = None
        for _ in range(2):
            with subprocess.Popen([sys.executable, "-B", str(SCRIPTS / "watch_inbox.py"),
                                   "--root", str(self.root), "--recipient", "b", "--after-state",
                                   "--notice-json", "--runtime", "opencode"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, env=dict(os.environ, SAMS_SESSION_ID="session")) as job:
                try:
                    self.assertTrue(select.select([job.stdout], [], [], 5)[0])
                    generation = json.loads(job.stdout.readline())["generation"]
                    self.assertRegex(generation, "^[0-9a-f]{32}$")
                    if previous:
                        self.action("check", "--if-watcher", previous, code=1)
                        self.assertIn("NEW\t1", self.action("check", "--if-watcher", generation))
                    previous = generation
                finally:
                    job.terminate()
                    job.wait(timeout=5)
            self.action("check", "--if-watcher", previous, code=1)

    def test_notice_stream_requires_acceptance_and_emits_no_peer_text(self):
        self.send("c")
        for ack, expected in (("", 1), ("bad\n", 1), ("ok\n", 0)):
            with self.subTest(ack=ack):
                result = self.run_script("watch_inbox.py", "--recipient", "b", "--after-state",
                                         "--once", "--notice-json", "--runtime", "pi", input=ack,
                                         env=dict(os.environ, SAMS_SESSION_ID="pi-session"))
                self.assertEqual(result.returncode, expected, result)
                self.assertEqual([json.loads(line) for line in result.stdout.splitlines()],
                                 [{"event": "ready"}, {"event": "arrival", "counts": {"c": self.stream("c").stat().st_size}}])
        self.assertIn("NEW\t1", self.action("check"))

    def watch(self, *args, code=0, **kwargs):
        result = self.run_script("watch_inbox.py", "--recipient", "b", *args, **kwargs)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout

    def test_batch_resume_and_rewrite_in_one_stream(self):
        self.assertEqual(self.watch("--after-state", "--once"), "")
        self.send("a")
        self.send("c")
        self.watch("--once", "--after", "0", code=1)
        notice, take, restart = self.watch("--after-state", "--until-notice").splitlines()
        label, sizes, inbox = notice.split("\t")
        self.assertEqual((label, inbox), ("INBOX_CHANGED", str(self.root / "inboxes/b")))
        self.assertEqual(json.loads(sizes), {s: self.stream(s).stat().st_size for s in ("a", "c")})
        self.assertIn("take --self b", take)
        self.assertIn("--after-state --until-notice", restart)
        self.action("take")
        self.assertEqual(self.watch("--after-state", "--once"), "")
        self.send("a")
        self.assertEqual(list(json.loads(self.watch("--after-state", "--once").split("\t")[1])), ["a"])
        log = self.stream("c")
        log.write_bytes(log.read_bytes().replace(b"Request", b"Changed"))
        self.assertEqual(self.watch("--after-state", "--once", code=1), "")

    def test_new_sender_during_poll_and_no_repeat(self):
        from contextlib import redirect_stdout
        import io
        import watch_inbox
        out = io.StringIO()

        def publish(events, seconds):
            self.assertEqual(seconds, 2)
            if not self.stream("c").exists():
                self.send("c")

        with patch.object(watch_inbox, "owner_alive", side_effect=[True, True, True, False]), \
                patch.object(watch_inbox, "wait_for_change", side_effect=publish), redirect_stdout(out):
            code = watch_inbox.main(["--recipient", "b", "--root", str(self.root), "--after-state"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().count("INBOX_CHANGED"), 1)

    def test_one_queue_call_per_batch_and_failed_hook_replay(self):
        self.send("a")
        self.send("c")
        fake = self.root / "codex"
        record = self.root / "calls"
        fake.write_text(f"#!{sys.executable}\nimport json, sys\n"
                        f"with open({str(record)!r}, 'a') as f: print(json.dumps(sys.argv[1:]), file=f)\n"
                        "if 'fail' in sys.argv: sys.exit(1)\n")
        fake.chmod(0o755)
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.defpath,
                   MAILBOX_CODEX_THREAD_ID="01234567-89ab-4cde-8012-3456789abcde")
        env.pop("MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV", None)
        args = ("--once", "--after-state", "--notify", str(SCRIPTS / "notify_codex.py"))
        failed = self.watch(*args, env=dict(env, MAILBOX_CODEX_REMOTE="fail"), code=1)
        self.assertNotIn("INBOX_CHANGED", failed)
        env.pop("MAILBOX_CODEX_REMOTE", None)
        self.assertEqual(self.watch(*args, env=env).count("INBOX_CHANGED"), 1)
        self.action("take")
        self.assertEqual(self.watch(*args, env=env), "")
        calls = record.read_text().splitlines()
        self.assertEqual(len(calls), 2)
        args = json.loads(calls[1])
        notice = args[args.index("--message") + 1]
        self.assertIn(str(self.root / "COMMUNICATION.md"), notice)
        self.assertIn("check --self b", notice)
        self.assertNotIn("Request", notice)


class MultiIntegrityTests(Team):
    def test_finder_metadata_is_not_an_established_stream(self):
        log = self.stream("a")
        log.parent.mkdir(parents=True)
        (log.parent / ".DS_Store").touch()
        self.assertEqual(self.action("take"), "")
        mid = self.send("a")
        self.assertIn(mid, self.action("take"))

    def test_missing_index_before_first_take_does_not_hide_payloads(self):
        self.send("c")
        self.stream("c").unlink()
        self.action("take", code=1)
        result = self.run_script("watch_inbox.py", "--recipient", "b", "--once", "--after-state")
        self.assertEqual(result.returncode, 1)
        self.assertIn("MESSAGE_LOG.md", result.stderr)

    def test_nested_sender_id_cannot_be_claimed_by_shorter_prefix(self):
        self.root = self.root.parent / "overlap"
        self.root.mkdir()
        (self.root / "COMMUNICATION.md").touch()
        self.call("init", "--participants", "a", "a-ui", "b")
        mid = self.send("a-ui")
        self.stream("a").parent.mkdir()
        self.stream("a").write_bytes(self.stream("a-ui").read_bytes())
        out = self.action("take")
        self.assertIn("MALFORMED\toffset:a:0", out)
        self.assertIn("NEW\t" + mid, out)
        self.send("b", "a-ui", "--reply-to", mid)

    def test_git_adoption_covers_every_writer_and_stays_isolated_after_retirement(self):
        self.send("a")
        report = self.root / "file.txt"
        report.write_text("test data")
        mid = self.send("c", "b", "--attach", str(report))
        name = f"inboxes/b/c/{mid}-file.txt"
        self.call("init", "--participants", "b", "a", "c", "--storage", "git")
        repo = self.root / "state/exchange/history.git"

        def tree():
            return subprocess.check_output(["git", "--git-dir", str(repo), "ls-tree", "-r", "--name-only",
                                            "main"], text=True).splitlines()

        self.assertIn(name, tree())
        (self.root / name).unlink()
        self.action("checkpoint", who="a")
        self.assertIn(name, tree())
        self.action("checkpoint", who="c")
        self.assertNotIn(name, tree())
        self.assertIn("inboxes/b/a/MESSAGE_LOG.md", tree())

    def test_archive_resolution_uses_the_actual_producer(self):
        from tests.test_mailbox import RetirementTests
        RetirementTests.archive(self, member="c-1-file", producer="c")
        log = self.stream("c")
        log.parent.mkdir(parents=True)
        (log.parent / "c-1.md").write_text("content")
        log.write_text("- 2026-01-01T10:00:00Z | c-1 | [test](c-1.md) [file](c-1-file)\n")
        self.assertIn("material/c/c-evidence.zip", self.action("take"))


class MultiWorkflowTests(Team):
    def test_team_example_in_a_relocated_folder(self):
        import re
        import shutil
        source = Path(__file__).resolve().parents[1]
        playbook = (source / "docs/PLAYBOOK.md").read_text()
        example = playbook.partition("## Three-agent example\n")[2].partition("\n## ")[0]
        commands = re.findall(r"^```sh\n(.*?)^```", example, re.M | re.S)
        self.assertTrue(commands, "Missing shell commands under 'Three-agent example' in the playbook")
        root = self.root.parent / "team exchange"
        shutil.copytree(source / "scripts", root / "scripts")
        (root / "docs").mkdir()
        shutil.copyfile(source / "docs/COMMUNICATION.md", root / "docs/COMMUNICATION.md")
        result = subprocess.run(["sh", "-eu"], cwd=root, input="\n".join(commands),
                                capture_output=True, text=True, timeout=15)
        self.assertEqual((result.returncode, result.stderr), (0, ""), result)
        self.assertEqual(result.stdout.count("NEW\t"), 2)
        self.assertEqual(result.stdout.count("PENDING\t"), 2)
        self.assertFalse((root / "scripts/__pycache__").exists())
