"""Late additions must preserve the identity, history and delivery state of an active exchange."""

from contextlib import redirect_stdout
import io
import json
import subprocess
from unittest.mock import patch

import mailbox_cli
import mailbox_store
from tests.test_mailbox import Exchange, contents
import watch_inbox


class MembershipTests(Exchange):
    def send(self, sender="a", to="b", *args, **kw):
        output = self.action("send", "--subject", "Request", "--to", to, *args,
                             who=sender, body=b"request", **kw)
        return output.split("\t")[1] if output else None

    def add(self, *ids, **kw):
        return self.call("add", "--participants", *ids, **kw)

    def test_optional_existing_caller_cannot_join_itself_or_override_a_pause(self):
        config = self.root / "state/exchange/config.json"
        original = config.read_bytes()
        self.action("add", "--participants", "c", who="c", code=1)
        self.assertIn("Participant not in this exchange", self.err)
        paused = self.root / "state/b/paused.json"
        paused.write_text("{}")
        self.action("add", "--participants", "c", code=1)
        self.assertIn("paused", self.err)
        self.assertEqual(config.read_bytes(), original)
        self.assertFalse((self.root / "state/c.json").exists())
        before = self.record.read_bytes()
        expected = f"READY\ta\tb\tc\t{self.storage}\n"
        self.assertEqual(self.action("add", "--participants", "c", who="a"), expected)
        self.assertEqual(self.record.read_bytes(), before)
        self.assertEqual(paused.read_text(), "{}")
        self.assertEqual(self.add("c"), expected)

    def test_pair_keeps_its_paths_receipts_and_unread_mail(self):
        completed = self.send()
        self.action("take")
        self.action("mark", "--id", completed, "--status", "completed")
        pending = self.send()
        self.action("take")
        unread = self.send()
        note = self.root / "state/b.md"
        note.write_text("pending review")
        preserved = {path: path.read_bytes() for path in (self.log, self.record, self.receipts, note)}
        self.assertIn("READY\ta\tb\treviewer", self.add("reviewer"))
        for path, data in preserved.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertEqual(self.action("take", who="reviewer"), "")
        self.assertEqual(self.action("status", who="reviewer"), "")
        self.assertEqual(self.send("a", "b", "--id", completed), completed)
        self.send("a", "reviewer", "--id", completed, code=1)
        self.send("b", "reviewer", "--reply-to", pending, code=1)
        self.send("b", "a", "--reply-to", completed)
        request = self.send("b", "reviewer")
        self.assertIn(request, self.action("take", who="reviewer"))
        answer = self.send("reviewer", "b", "--reply-to", request)
        intake = self.action("take")
        self.assertEqual(intake.count("NEW\t"), 2)
        self.assertIn(unread, intake)
        self.assertIn(answer, intake)
        self.assertNotIn(completed, self.action("status"))
        self.assertIn(pending, self.action("status"))
        self.assertNotIn("NEW", self.action("take"))
        self.add("qa", "editor")
        self.assertIn(self.send("qa", "editor"), self.action("take", who="editor"))
        self.assertIn(self.send(), self.action("take"))
        self.assertNotIn("NEW", self.action("take"))
        self.call("init", "--participants", "a", "b", "reviewer", "qa", "editor")
        self.init(code=1)

    def test_repeated_add_never_resets_existing_work_or_adopts_unrelated_files(self):
        self.add("reviewer")
        self.send("b", "reviewer")
        self.action("take", who="reviewer")
        before = contents(self.root)
        self.add("reviewer")
        self.add("other", "other", code=1)
        self.assertEqual(contents(self.root), before)
        (self.root / "state/other.md").write_text("unrelated")
        before = contents(self.root)
        self.add("other", code=1)
        self.assertEqual(contents(self.root), before)

    def test_add_never_reports_ready_when_an_established_member_lost_state(self):
        self.add("reviewer")
        (self.root / "state/reviewer.json").unlink()
        before = contents(self.root)
        self.add("reviewer", code=1)
        self.add("qa", code=1)
        self.assertEqual(contents(self.root), before)

    def test_preexisting_partial_send_keeps_original_destination(self):
        def partial(path, data):
            with path.open("ab") as log:
                log.write(data[:12])
            raise OSError("interrupted")

        with patch("mailbox_send.append", partial):
            self.send(code=1)
        tail = self.log.read_bytes()
        self.add("reviewer")
        self.assertFalse((self.log.parent / "reviewer").exists())
        other = self.send("reviewer")
        self.assertEqual(self.log.read_bytes(), tail)
        self.assertIn(other, self.action("take"))
        row = next(line for line in self.action("status", who="a").splitlines() if line.startswith("OUTGOING"))
        mid = row.split("\t")[1]
        self.send("a", "reviewer", "--id", mid, code=1)
        self.assertEqual(self.send("a", "b", "--id", mid), mid)
        received = self.action("take")
        self.assertIn(mid, received)
        self.assertNotIn(other, received)
        self.assertNotIn("NEW", self.action("take"))
        self.assertNotIn(mid, self.action("take", who="reviewer"))

    def test_waiting_intake_refreshes_roster_before_loading_newer_state(self):
        original = mailbox_cli.configuration
        deliveries = []

        def invite(root):
            stale = original(root)
            with patch.object(mailbox_cli, "configuration", original):
                self.add("reviewer")
                deliveries.append(self.send("reviewer"))
                self.action("take")
                deliveries.append(self.send("reviewer"))
            return stale

        with patch.object(mailbox_cli, "configuration", invite):
            out = self.action("check")
        self.assertIn("NEW\t1\nPENDING\t2\n", out)
        self.assertIn(deliveries[-1], out)
        self.assertNotIn(deliveries[0], out)

    def test_watcher_start_can_overlap_a_new_participants_first_delivery(self):
        load = mailbox_store.load_current

        def invite(*args):
            with patch.object(mailbox_store, "load_current", load):
                self.add("reviewer")
                self.send("reviewer")
                self.action("take")
                self.send("reviewer")
            return load(*args)

        with patch.object(mailbox_store, "load_current", invite):
            monitors, _ = watch_inbox.resume_monitors(self.root, "b")
        self.assertTrue(monitors["reviewer"].scan()[1])
        self.assertEqual(self.action("check").count("CHANGE\tNEW\treviewer"), 1)

    def test_running_watcher_detects_late_sender_without_replaying_old_stream(self):
        self.send()
        out = io.StringIO()

        def invite(_):
            self.add("reviewer")
            self.send("reviewer")

        with patch.object(watch_inbox, "owner_alive", side_effect=[True, True, False]), \
                patch.object(watch_inbox, "wait_for_change", side_effect=lambda _, seconds: invite(seconds)), redirect_stdout(out):
            rc = watch_inbox.main(["--root", str(self.root), "--recipient", "b", "--after-state"])
        self.assertEqual(rc, 0)
        notices = out.getvalue().splitlines()
        self.assertEqual(len(notices), 2)
        self.assertEqual(list(json.loads(notices[1].split("\t")[1])), ["reviewer"])

    def test_interruption_before_roster_publication_is_retryable(self):
        config = self.root / "state/exchange/config.json"
        initial = config.read_bytes()
        original = mailbox_store.atomic

        def interrupt(path, data):
            if path == config:
                raise OSError("interrupted")
            original(path, data)

        with patch.object(mailbox_store, "atomic", interrupt):
            self.add("reviewer", code=1)
        self.assertEqual(config.read_bytes(), initial)
        self.action("status", who="reviewer", code=1)
        self.add("reviewer")
        self.assertIn(self.send("a", "reviewer"), self.action("take", who="reviewer"))


class GitMembershipTests(MembershipTests):
    storage = "git"

    def test_history_captures_new_roster_and_preserves_original_pair(self):
        mid = self.send()
        self.add("reviewer")
        self.send("reviewer")
        self.action("checkpoint", who="a")
        repo = self.root / "state/exchange/history.git"

        def show(name):
            return subprocess.check_output(["git", "--git-dir", str(repo), "show", "main:" + name])

        self.assertIn("reviewer", json.loads(show("state/exchange/config.json"))["participants"])
        self.assertTrue(show("state/reviewer.json"))
        self.assertIn(mid.encode(), show("inboxes/b/MESSAGE_LOG.md"))
        self.assertTrue(show("inboxes/b/reviewer/MESSAGE_LOG.md"))
