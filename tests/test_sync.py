"""Independent replicas with deliberately incomplete, reordered and conflicting transfers."""

from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import mailbox_cli
import watch_inbox
from mailbox_store import digest, encode
from tests.replica_watcher import idle_without_stdlib, managed_start


class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.cloud = {}
        for who in ("alice", "bob", "carol"):
            docs = self.base / who / "docs"
            docs.mkdir(parents=True)
            (docs / "COMMUNICATION.md").touch()
            self.cloud[who] = self.base / ("sync " + who)
            self.cloud[who].mkdir()
        ready = self.run_cli("alice", "init", "--self", "alice", "--participants", "alice", "bob",
                             "--sync-folder", self.cloud["alice"])
        self.assertIn("\tsync\t", ready)
        self.join("bob", ready)
        self.mirror("bob", "alice")

    def join(self, who, ready):
        self.mirror("alice", who)
        return self.run_cli(who, "join", "--self", who, "--sync-folder", self.cloud[who],
                            "--exchange", ready.strip().split("\t")[-1])

    def mirror(self, sender, recipient):
        for path in self.cloud[sender].iterdir():
            dest = self.cloud[recipient] / path.name
            if not dest.exists():
                shutil.copyfile(path, dest)

    def run_cli(self, who, *args, body=b"", code=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = mailbox_cli.main(["--root", str(self.base / who), *map(str, args)], io.BytesIO(body))
        self.err = err.getvalue()
        self.assertEqual(result, code, (args, out.getvalue(), self.err))
        return out.getvalue()

    def action(self, who, command, *args, **kwargs):
        return self.run_cli(who, command, "--self", who, *args, **kwargs)

    def send(self, *args, sender="alice", to="bob", body=b"payload", expected="QUEUED"):
        out = self.action(sender, "send", "--subject", "Request", "--to", to, *args, body=body)
        self.assertTrue(out.startswith(expected + "\t"), (out, self.err))
        return out.split("\t")[1]

    def watch(self, who):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = watch_inbox.main(["--root", str(self.base / who), "--recipient", who, "--after-state", "--once"])
        self.err = err.getvalue()
        self.assertEqual(result, 0, self.err)
        return out.getvalue()

    def test_one_command_binds_and_imports_synced_work(self):
        key = self.send()
        self.mirror("alice", "bob")
        managed_start(self, self.base / "bob", key)

    def test_batch_keeps_import_acknowledgements_and_final_replies_separate(self):
        first, second, reserved = self.send(), self.send(), self.send()
        self.mirror("alice", "bob")
        self.action("bob", "take")
        self.assertIn("QUEUED", self.action("bob", "reply", reserved, "--complete", body=b"done"))
        record = self.base / "bob/state/bob.json"
        before = record.read_bytes()
        shared = {p.name: p.read_bytes() for p in self.cloud["bob"].iterdir()}
        with patch("mailbox_sync.synchronize", side_effect=AssertionError):
            self.action("bob", "mark", "--id", first, reserved, "--status", "completed", code=1)
            self.assertIn("reply", self.err)
            self.assertEqual(record.read_bytes(), before)
            out = self.action("bob", "mark", "--id", first, second, "--status", "completed", "--note", "read")
        self.assertEqual(out, "MARKED\t2\nPENDING\t1\nBLOCKED\t0\n")
        self.assertEqual(json.loads(record.read_bytes())["incoming"], {reserved: json.loads(before)["incoming"][reserved]})
        self.assertEqual(shared, {p.name: p.read_bytes() for p in self.cloud["bob"].iterdir()})
        self.mirror("bob", "alice")
        self.action("alice", "status")
        self.mirror("alice", "bob")
        self.assertIn("PENDING\t0", self.action("bob", "status", "--summary"))

    def test_membership_self_checks_the_bound_writer_without_changing_creator_rights(self):
        def shared():
            return {p.name: p.read_bytes() for p in self.cloud["alice"].iterdir()}

        before = shared()
        self.run_cli("alice", "add", "--self", "bob", "--participants", "carol", code=1)
        self.assertIn("bound participant", self.err)
        self.action("bob", "add", "--participants", "carol", code=1)
        self.assertIn("creator", self.err)
        self.assertEqual(shared(), before)
        self.assertIn("READY\talice\tbob\tcarol\tsync", self.action("alice", "add", "--participants", "carol"))

    def test_first_import_after_python_removal(self):
        with idle_without_stdlib(self, self.base / "bob"):
            mid = self.send()
            self.mirror("alice", "bob")
        self.assertIn(mid, self.action("bob", "check"))
        self.assertIn("NEW\t0", self.action("bob", "check"))

    def test_two_profiles_keep_local_roots_private_through_a_folder_move(self):
        import mailbox_sync_io as sync
        for who, provider in (("alice", "owncloud/company"), ("bob", "owncloud/office")):
            root = self.base / ("cloud-" + who)
            root.mkdir()
            self.cloud[who] = self.cloud[who].rename(root / "Team")
            with patch.object(sync, "_settings", return_value=self.base / (who + ".settings")), redirect_stdout(io.StringIO()):
                sync.configure(provider, root)
                self.action(who, "rebind", "--sync-folder", root / "Team", "--sync-root", provider, "--apply")
        with patch.object(sync, "_settings", return_value=self.base / "alice.settings"):
            mid = self.send()
        self.mirror("alice", "bob")
        with patch.object(sync, "_settings", return_value=self.base / "bob.settings"):
            self.assertIn(mid, self.action("bob", "check"))
            reply = self.action("bob", "reply", mid, "--complete", body=b"done").split("\t")[1]
            original = self.base / "bob"
            moved = original.rename(self.base / "other local folder")
            for file in moved.rglob("*"):
                if file.is_file():
                    self.assertNotIn(bytes(self.base), file.read_bytes())
            self.assertIn("OK\tSYNC_FOLDER", self.run_cli(moved, "doctor", "--self", "bob", "--audit"))
        self.mirror("bob", "alice")
        with patch.object(sync, "_settings", return_value=self.base / "alice.settings"):
            self.assertIn(reply, self.action("alice", "check"))
            self.assertIn("NEW\t0", self.action("alice", "check"))
        self.mirror("alice", "bob")
        with patch.object(sync, "_settings", return_value=self.base / "bob.settings"):
            self.assertIn("PENDING\t0", self.run_cli(moved, "status", "--self", "bob", "--summary"))
            self.assertFalse(original.exists())
        for file in self.cloud["bob"].iterdir():
            self.assertNotIn(bytes(self.base), file.read_bytes())

    def test_move_cannot_hide_a_message_id_while_publication_is_in_progress(self):
        import mailbox_sync
        synchronize = mailbox_sync.synchronize
        target = self.base / "moved"
        move = ("alice", "rebind", "--sync-folder", target, "--apply")

        def finish_sync(store):
            self.cloud["alice"] = self.cloud["alice"].rename(target)
            self.action(*move, code=1)
            return synchronize(store)

        with patch.object(mailbox_sync, "synchronize", side_effect=finish_sync):
            mid = self.send()
        self.assertIn("REBOUND", self.action(*move))
        self.action("alice", "status")
        self.mirror("alice", "bob")
        self.assertIn(mid, self.action("bob", "check"))
        self.assertIn("NEW\t0", self.action("bob", "check"))

    def test_apply_checks_local_access_and_each_payload_once_then_confirms_the_saved_binding(self):
        import mailbox_access
        import mailbox_audit
        mid = self.send()
        self.mirror("alice", "bob")
        self.action("bob", "check")
        root = self.base / "bob"
        self.cloud["bob"] = moved = self.cloud["bob"].rename(self.base / "moved")
        args = ("bob", "rebind", "--sync-folder", moved)
        with patch.object(mailbox_access, "write_probe", wraps=mailbox_access.write_probe) as writes:
            self.assertIn("VERIFIED", self.action(*args))
            writes.assert_not_called()
            with patch.object(mailbox_audit, "inspect_payload", wraps=mailbox_audit.inspect_payload) as payloads:
                result = self.action(*args, "--apply")
        self.assertCountEqual([c.args[0] for c in writes.call_args_list],
                              [root / "state", root / "state/bob", root / "inboxes"])
        self.assertEqual([c.args[2] for c in payloads.call_args_list], [mid])
        self.assertIn("OK\tREBIND\tLocal access, records and target checked. Transfer untested. No rechecks.", result)
        self.assertIn("REBOUND\tbob\t", result)

    def test_apply_stops_before_save_on_denied_writes_or_unsafe_material(self):
        moved = self.cloud["bob"].rename(self.base / "moved")
        args = ("bob", "rebind", "--sync-folder", moved, "--apply")
        local = self.base / "bob"
        config = local / "state/exchange/config.json"
        original = config.read_bytes()
        with patch("mailbox_access.write_probe", side_effect=PermissionError("denied")):
            result = self.action(*args, code=1)
        self.assertIn("FAIL\tSAMS_FOLDER", result)
        self.assertNotIn("REBOUND", result)
        self.assertEqual(config.read_bytes(), original)
        material = local / "material/bob"
        material.mkdir(parents=True, exist_ok=True)
        material.rmdir()
        material.symlink_to(moved, target_is_directory=True)
        self.assertNotIn("REBOUND", self.action(*args, code=1))
        self.assertEqual(config.read_bytes(), original)

    def test_move_guidance_distinguishes_confirmed_success_and_unverified_legacy_moves(self):
        project = Path(__file__).resolve().parents[1]
        for guide in ("docs/SYNC.md", "plugins/sams/skills/sams-setup/PATHS.md"):
            text = (project / guide).read_text()
            self.assertIn("OK REBIND", text)
            self.assertIn("REBOUND", text)
            self.assertIn("--apply", text)
        guide = (project / "docs/SYNC.md").read_text()
        fallback = next(line for line in guide.splitlines() if "`REBOUND`" in line and "doctor" in line)
        for term in ("`OK REBIND`", "`doctor`", "`doctor --audit`"):
            self.assertIn(term, fallback)

    def test_applied_move_does_not_claim_success_if_configuration_or_destination_changed(self):
        import mailbox_sync_members
        save = mailbox_sync_members.save
        old = self.cloud["bob"]
        moved = old.rename(self.base / "moved")
        args = ("bob", "rebind", "--sync-folder", moved, "--apply")
        with patch.object(mailbox_sync_members, "save"):
            self.assertNotIn("REBOUND", self.action(*args, code=1))
        self.assertIn("verify", self.err.lower())

        def replaced(root, config):
            save(root, config)
            moved.rename(old)
            moved.mkdir()

        with patch.object(mailbox_sync_members, "save", side_effect=replaced):
            result = self.action(*args, code=1)
        self.assertNotIn("REBOUND", result)
        self.assertIn("doctor --self bob --audit", self.err)
        self.assertTrue((old / "manifest.json").is_file())
        self.assertFalse(any(moved.iterdir()))

    def test_applied_move_preserves_material_and_membership_warnings(self):
        material = self.base / "bob/material/bob"
        material.mkdir(parents=True, exist_ok=True)
        (material / "plan.txt").write_text("private")
        self.action("alice", "add", "--participants", "carol")
        self.mirror("alice", "bob")
        moved = self.cloud["bob"].rename(self.base / "moved")
        result = self.action("bob", "rebind", "--sync-folder", moved, "--apply")
        self.assertIn("WARN\tLOCAL_MATERIAL", result)
        self.assertIn("WARN\tMEMBERSHIP", result)
        self.assertIn("REBOUND", result)
        self.assertEqual((material / "plan.txt").read_text(), "private")
        self.assertNotIn("carol", json.loads((self.base / "bob/state/exchange/config.json").read_bytes())["participants"])

    def test_move_preserves_queued_final_reply_and_rolls_back_without_reinitializing(self):
        mid = self.send()
        self.mirror("alice", "bob")
        self.action("bob", "check")
        reply = self.action("bob", "reply", mid, "--complete", body=b"done").split("\t")[1]
        local = self.base / "bob"
        def records():
            return {file.relative_to(local): file.read_bytes() for file in local.rglob("*") if file.is_file()}
        before = records()
        original = self.cloud["bob"]
        self.cloud["bob"] = original.rename(self.base / "renamed")
        target = self.cloud["bob"]
        args = ("bob", "rebind", "--sync-folder", target)
        self.assertIn("VERIFIED", self.action(*args))
        self.assertEqual(before, records())
        self.assertIn("REBOUND", self.action(*args, "--apply"))
        changed = records()
        self.assertEqual([str(p) for p in before if changed[p] != before[p]], ["state/exchange/config.json"])
        self.assertIn("OK\tSYNC_FOLDER", self.action("bob", "doctor", "--audit"))
        self.cloud["bob"] = target.rename(original)
        self.action("bob", "rebind", "--sync-folder", original, "--apply")
        self.assertEqual(before, records())
        self.mirror("bob", "alice")
        self.assertIn(reply, self.action("alice", "check"))
        self.mirror("alice", "bob")
        self.assertIn("PENDING\t0", self.action("bob", "status", "--summary"))
        self.assertIn("IMPORTED", self.action("bob", "status", "--sent", reply))
        self.assertIn("NEW\t0", self.action("alice", "check"))

    def test_rebind_rejects_split_writer_partial_copy_conflict_and_active_watcher(self):
        from mailbox_store import lock
        self.send()
        self.mirror("alice", "bob")
        self.action("bob", "check")
        local = self.base / "bob"
        config = local / "state/exchange/config.json"
        before = config.read_bytes()
        original = self.cloud["bob"]
        target = self.base / "moved"
        args = ("bob", "rebind", "--sync-folder", target, "--apply")
        shutil.copytree(original, target)
        self.action(*args, code=1)
        self.assertIn("original", self.err.lower())
        original.rename(self.base / "offline")
        for file in (target / "manifest.json", next(target.glob("claim-*")), next(target.glob("msg-*")),
                     next(target.glob("ack-*"))):
            data = file.read_bytes()
            file.unlink()
            self.action(*args, code=1)
            file.write_bytes(data + b"x")
            self.action(*args, code=1)
            file.write_bytes(data)
        conflict = target / "conflict.json"
        conflict.touch()
        self.action(*args, code=1)
        conflict.unlink()
        slot = local / "state/bob/watcher.lock"
        slot.mkdir(exist_ok=True)
        with lock(slot):
            self.action(*args, code=1)
        waiter = local / "state/bob/claude-waiter.lock"
        waiter.mkdir()
        with lock(waiter):
            self.action(*args, code=1)
        payload = next((local / "inboxes/bob").glob("alice-*.md"))
        data = payload.read_bytes()
        payload.write_bytes(data + b"x")
        self.action(*args, code=1)
        payload.write_bytes(data)
        self.assertEqual(config.read_bytes(), before)
        self.action(*args)

    def test_move_rechecks_source_before_commit_and_rejects_a_root_surrounding_local_state(self):
        import mailbox_sync
        import mailbox_sync_io as sync
        old = self.cloud["alice"]
        target = old.rename(self.base / "new")
        config = self.base / "alice/state/exchange/config.json"
        before = config.read_bytes()
        args = ("alice", "rebind", "--sync-folder", target, "--apply")
        with patch.object(sync, "_settings", return_value=self.base / "roots.json"), redirect_stdout(io.StringIO()):
            sync.configure("onedrive/work", self.base)
            self.action(*args, "--sync-root", "onedrive/work", code=1)

        verify = mailbox_sync.verify_move

        def delayed(*params):
            verify(*params)
            shutil.copytree(target, old)

        with patch.object(mailbox_sync, "verify_move", delayed):
            self.action(*args, code=1)
        self.assertEqual(config.read_bytes(), before)

    def test_root_changes_require_verified_rebind_and_allow_full_path_fallback(self):
        import mailbox_sync_io as sync
        old = self.base / "old"
        new = self.base / "new"
        old.mkdir()
        target = self.cloud["alice"].rename(old / "Team")
        args = ("alice", "rebind", "--sync-folder")
        key = "owncloud/company"
        registry = self.base / "private/roots.json"
        with patch.object(sync, "_settings", return_value=registry), redirect_stdout(io.StringIO()):
            sync.configure(key, old)
            self.action(*args, target, "--sync-root", key, "--apply")
            old.rename(new)
            sync.configure(key, new, str(old))
            self.action("alice", "doctor", code=1)
            self.assertIn("rebind", self.err)
            self.assertFalse(old.exists())
            self.action(*args, new / "Team", "--sync-root", key, "--previous-root", old, "--apply")
            self.assertIn("OK\tSYNC_FOLDER", self.action("alice", "doctor"))
            registry.unlink()
            with patch.object(watch_inbox, "resume_monitors", side_effect=AssertionError("started without account")):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
                    result = watch_inbox.main(["--root", str(self.base / "alice"), "--recipient", "alice",
                                               "--after-state", "--once"])
                self.assertNotEqual(result, 0)
                self.assertIn("Configure SAMS", err.getvalue())
            self.action(*args, new / "Team", "--previous-root", old, "--apply", code=1)
            self.action(*args, new / "Team", "--previous-root", new, "--apply")
            self.assertIn("OK\tSYNC_FOLDER", self.action("alice", "doctor"))
            self.assertFalse(registry.exists())

    def test_codex_wake_covers_later_imports_without_treating_pending_as_unread(self):
        self.send()
        self.send()
        self.mirror("alice", "bob")
        self.assertIn("NEW\t2", self.action("bob", "check"))
        _, store = watch_inbox.resume_monitors(self.base / "bob", "bob")
        with patch.object(watch_inbox, "stream_notice") as submit:
            wake = watch_inbox.BatchedNotices(store, submit)
            for _ in range(2):
                self.send()
                self.mirror("alice", "bob")
                self.assertIn("INBOX_CHANGED", self.watch("bob"))
                wake({"alice": store.inbox("alice").stat().st_size})
            submit.assert_called_once()
            self.assertIn("NEW\t2\nPENDING\t4\nBLOCKED\t0", self.action("bob", "check"))
            wake({})
            submit.assert_called_once()
            self.assertIn("NEW\t0\nPENDING\t4\nBLOCKED\t0", self.action("bob", "check"))

    def test_round_trip_binary_ack_before_intake_and_final_reply_retry(self):
        attachment = self.base / "data.bin"
        attachment.write_bytes(bytes(range(256)))
        self.action("alice", "checkpoint", "--stdin", body=b"PRIVATE")
        mid = self.send("--attach", attachment)
        for path in self.cloud["alice"].iterdir():
            self.assertFalse(path.name.startswith("."))
            self.assertNotIn(b"PRIVATE", path.read_bytes())
            self.assertNotIn(bytes(self.base), path.read_bytes())
        self.assertIn("OLDEST_QUEUED", self.action("alice", "status", "--summary"))
        self.mirror("alice", "bob")
        self.assertIn("INBOX_CHANGED", self.watch("bob"))
        self.mirror("bob", "alice")
        self.assertEqual(self.action("alice", "status", "--sent", mid), f"LOCAL\t1\nUNKNOWN\t{mid}\tbob\tQUEUED\n")
        self.assertEqual(self.watch("alice"), "")
        self.assertIn("bob\tIMPORTED", self.action("alice", "status", "--sent"))
        check = self.action("bob", "check", "--read")
        self.assertIn("FULL", check)
        self.assertEqual((self.base / "bob/inboxes/bob" / (mid + "-data.bin")).read_bytes(), attachment.read_bytes())
        reply = ("bob", "reply", mid, "--complete")
        first = self.action(*reply, body=b"accepted")
        self.assertTrue(first.startswith("QUEUED\t"))
        rid = first.split("\t")[1]
        self.mirror("bob", "alice")
        self.assertIn(rid, self.action("alice", "take"))
        self.mirror("alice", "bob")
        self.assertEqual(self.watch("bob"), "")
        self.assertIn("PENDING\t0", self.action("bob", "status", "--summary"))
        result = self.action(*reply, body=b"accepted")
        self.assertIn("SENT\t" + rid, result)
        self.assertIn("MARKED\t" + mid, result)
        self.assertEqual(self.watch("bob"), "")
        self.assertEqual(len(list(self.cloud["bob"].glob("msg-*"))), 2)

    def test_queue_guidance_is_scoped_and_distinguishes_intermediate_replies(self):
        first, second = self.send(), self.send()
        self.mirror("alice", "bob")
        self.action("bob", "check")
        self.action("bob", "reply", first, body=b"update")
        self.assertIn("request stays open", self.err)
        self.assertNotIn("automatically completes", self.err)
        self.action("bob", "reply", first, "--complete", body=b"final")
        self.assertIn("this request only", self.err)
        self.assertNotIn("End this task", self.err)
        self.mirror("bob", "alice")
        self.watch("alice")
        with patch("mailbox_sync.time.time", return_value=4102444800):
            self.action("bob", "status", "--summary")
            self.assertIn("acknowledgement", self.err)
            self.assertNotIn("peer watcher", self.err)
        self.mirror("alice", "bob")
        self.watch("bob")
        remaining = self.action("bob", "status")
        self.assertIn(second, remaining)
        self.assertNotIn(first, remaining)

    def queued_final(self):
        mid = self.send()
        self.mirror("alice", "bob")
        self.action("bob", "take")
        queued = self.action("bob", "reply", mid, "--complete", body=b"done")
        self.assertIn("QUEUED\t", queued)
        self.assertIn("No lookups", self.err)
        self.assertIn("completes on verified import", self.err)
        self.assertIn("pending", self.err)
        self.assertIn(f"PENDING\t{mid}", self.action("bob", "status", "--limit", 10))
        self.mirror("bob", "alice")
        self.watch("alice")
        return mid, queued.split("\t")[1]

    def test_interrupted_settlement_resumes_from_verified_ack_without_new_arrival(self):
        mid, rid = self.queued_final()
        self.mirror("alice", "bob")
        with patch("mailbox_sync.mark", side_effect=OSError("interrupted after acknowledgement")):
            self.watch("bob")
        self.assertIn("SYNC_PENDING", self.err)
        self.assertIn("IMPORTED", self.action("bob", "status", "--sent", rid))
        self.assertIn(mid, self.action("bob", "status", "--limit", 10))
        self.assertEqual(self.watch("bob"), "")
        self.assertNotIn(mid, self.action("bob", "status", "--limit", 10))
        self.assertNotIn("MARKED", self.watch("bob"))
        self.assertIn("MARKED", self.action("bob", "reply", mid, "--complete", body=b"done"))

    def test_legacy_reservation_or_manual_disposition_needs_explicit_resolution(self):
        from mailbox_store import Store, configuration
        legacy, rid = self.queued_final()
        root = self.base / "bob"
        store = Store(root, "bob", configuration(root))
        store.load()
        store.incoming[legacy].pop("completeOnImport", None)
        store.save()
        blocked, _ = self.queued_final()
        self.action("bob", "mark", "--id", blocked, "--status", "blocked", "--ref", "investigate")
        pending, _ = self.queued_final()
        self.action("bob", "mark", "--id", pending, "--status", "pending", "--ref", "manual")
        self.mirror("alice", "bob")
        self.watch("bob")
        status = self.action("bob", "status")
        self.assertIn(f"PENDING\t{legacy}", status)
        self.assertIn(f"BLOCKED\t{blocked}", status)
        self.assertIn(f"PENDING\t{pending}", status)
        result = self.action("bob", "reply", legacy, "--complete", body=b"done")
        self.assertIn("SENT\t" + rid, result)
        self.assertIn("MARKED\t" + legacy, result)

    def test_bad_ack_or_changed_reply_never_settles(self):
        mid, rid = self.queued_final()
        self.mirror("alice", "bob")
        ack, = [p for p in self.cloud["bob"].glob("ack-*") if rid.encode() in p.read_bytes()]
        good = ack.read_bytes()
        ack.write_bytes(b"{}")
        self.watch("bob")
        self.assertIn(mid, self.action("bob", "status", "--limit", 10))
        ack.write_bytes(good)
        (self.base / "bob/inboxes/alice" / (rid + ".md")).write_bytes(b"changed")
        self.watch("bob")
        self.assertIn("SYNC_BLOCKED", self.err)
        self.assertIn(mid, self.action("bob", "status", "--limit", 10))

    def test_legacy_retry_requires_current_verification_of_cached_import(self):
        mid, rid = self.queued_final()
        self.action("bob", "mark", "--id", mid, "--status", "pending", "--ref", "manual")
        self.mirror("alice", "bob")
        self.watch("bob")
        self.assertIn("IMPORTED", self.action("bob", "status", "--sent", rid))
        ack, = [p for p in self.cloud["bob"].glob("ack-*") if rid.encode() in p.read_bytes()]
        ack.write_bytes(b"{}")
        not_finished = self.action("bob", "reply", mid, "--complete", body=b"done", code=1)
        self.assertNotIn("MARKED", not_finished)
        self.assertIn(mid, self.action("bob", "status", "--limit", 10))

    def test_provider_warning_takes_priority_over_routine_stop_hint(self):
        mid = self.send()
        self.mirror("alice", "bob")
        self.action("bob", "take")
        (self.cloud["bob"] / "conflict.json").touch()
        self.assertIn("QUEUED", self.action("bob", "reply", mid, "--complete", body=b"done"))
        self.assertIn("SYNC_BLOCKED", self.err)
        self.assertNotIn("No lookups", self.err)

    def test_concurrent_block_cancels_the_queued_completion_hint(self):
        import mailbox_sync
        mid = self.send()
        self.mirror("alice", "bob")
        self.action("bob", "take")
        sync = mailbox_sync.synchronize

        def block(store):
            self.action("bob", "mark", "--id", mid, "--status", "blocked", "--ref", "manual")
            return sync(store)

        with patch.object(mailbox_sync, "synchronize", side_effect=block):
            output = self.action("bob", "reply", mid, "--complete", body=b"done")
        self.assertIn("QUEUED", output)
        self.assertNotIn("completes on verified import", self.err)

    def test_explicit_retry_cannot_bypass_changed_bytes_during_confirmation(self):
        import mailbox_sync
        mid, rid = self.queued_final()
        self.mirror("alice", "bob")
        sync = mailbox_sync.synchronize
        for who, key in (("bob", mid), ("alice", rid)):
            path = self.base / "bob/inboxes" / who / (key + ".md")
            original = path.read_bytes()

            def change(store):
                path.write_bytes(b"changed")
                sync(store)

            with self.subTest(who=who), patch.object(mailbox_sync, "synchronize", side_effect=change):
                result = self.action("bob", "reply", mid, "--complete", body=b"done", code=1)
                self.assertNotIn("MARKED", result)
                self.assertIn(mid, self.action("bob", "status", "--limit", 10))
            path.write_bytes(original)

    def test_bad_reply_and_unrelated_placeholder_do_not_strand_valid_confirmations(self):
        requests = [self.send(), self.send()]
        self.mirror("alice", "bob")
        self.action("bob", "take")
        first, second = sorted(requests)
        bad = self.action("bob", "reply", first, "--complete", body=b"done").split("\t")[1]
        self.action("bob", "reply", second, "--complete", body=b"ok")
        self.mirror("bob", "alice")
        self.watch("alice")
        self.mirror("alice", "bob")
        (self.cloud["bob"] / "waiting.owncloud").touch()
        (self.base / "bob/inboxes/alice" / (bad + ".md")).write_bytes(b"changed")
        self.watch("bob")
        self.assertIn("SYNC_BLOCKED", self.err)
        status = self.action("bob", "status", "--limit", 10)
        self.assertIn(first, status)
        self.assertNotIn(second, status)

    def test_access_denial_is_distinct_from_corrupt_records_or_delay(self):
        with patch("mailbox_sync.check_folder", side_effect=PermissionError(1, "denied", "private")):
            self.watch("bob")
        self.assertIn("SYNC_PENDING\tAccess denied", self.err)
        self.assertNotIn("private", self.err)
        with patch("mailbox_sync_io.check_folder", side_effect=PermissionError(1, "denied", "private")):
            report = self.action("bob", "doctor", "--audit", code=1)
        self.assertIn("FAIL\tSYNC_FOLDER\tAccess denied", report)
        self.assertNotIn("private", report)

    def test_offline_send_repair_missing_export_and_lost_ack(self):
        folder = self.cloud["alice"]
        moved = folder.rename(self.base / "paused")
        mid = self.send()
        self.assertIn("SYNC_PENDING", self.err)
        self.assertIn("Do not recreate", self.err)
        audit = self.action("alice", "doctor", "--audit", code=1)
        self.assertIn("OK\tRECORDS", audit)
        self.assertIn("Do not recreate", audit)
        self.assertFalse(folder.exists())
        moved.rename(folder)
        self.action("alice", "status")
        message, = folder.glob("msg-*")
        original = message.read_bytes()
        message.unlink()
        self.assertEqual(self.send("--id", mid), mid)
        self.assertEqual(message.read_bytes(), original)
        self.mirror("alice", "bob")
        self.assertIn(mid, self.action("bob", "take"))
        ack, = self.cloud["bob"].glob("ack-*")
        ack.unlink()
        self.assertNotIn(mid, self.action("bob", "take"))
        self.assertTrue(ack.exists())
        self.mirror("bob", "alice")
        self.assertEqual(self.send("--id", mid, expected="SENT"), mid)
        (folder / ack.name).unlink()
        self.action("alice", "status")
        self.assertIn("IMPORTED", self.action("alice", "status", "--sent"))

    def test_returning_final_reply_cannot_overwrite_a_reopened_request(self):
        import mailbox_sync
        request = self.send()
        self.mirror("alice", "bob")
        self.action("bob", "take")
        sync = mailbox_sync.synchronize

        def reopen(store):
            sync(store)
            self.mirror("bob", "alice")
            self.watch("alice")
            self.mirror("alice", "bob")
            for status in ("completed", "pending"):
                self.action("bob", "mark", "--id", request, "--status", status, "--ref", "manual")
            sync(store)

        with patch.object(mailbox_sync, "synchronize", side_effect=lambda store, **kw:
                          sync(store, **kw) if kw else reopen(store)):
            output = self.action("bob", "reply", request, "--complete", body=b"done", code=1)
        self.assertIn("SENT", output)
        self.assertNotIn("MARKED", output)
        self.assertIn("Request changed", self.err)
        self.assertIn(f"PENDING\t{request}", self.action("bob", "status"))

    def test_gap_torn_file_placeholder_and_delayed_delivery(self):
        first, second = self.send(), self.send()
        early, late = sorted(self.cloud["alice"].glob("msg-*"))
        folder = self.cloud["bob"]
        shutil.copy(late, folder)
        self.assertEqual(self.watch("bob"), "")
        self.assertIn("SYNC_PENDING", self.err)
        target = folder / early.name
        placeholder = folder / (early.name + ".ownCloud")
        placeholder.touch()
        self.assertEqual(self.watch("bob"), "")
        placeholder.unlink()
        target.write_bytes(early.read_bytes()[:20])
        self.assertIn("NEW\t0", self.action("bob", "check"))
        self.assertFalse(list(folder.glob("ack-*")))
        shutil.copy(early, target)
        entries = self.action("bob", "take")
        self.assertLess(entries.index(first), entries.index(second))
        self.assertEqual(self.watch("bob"), "")
        self.assertEqual(len(list(folder.glob("ack-*"))), 2)

    def test_late_member_and_conflicting_route_do_not_block_other_sender(self):
        first = self.send()
        ready = self.run_cli("alice", "add", "--participants", "carol")
        self.join("carol", ready)
        other = self.send(sender="carol")
        self.mirror("carol", "bob")
        msg, = self.cloud["alice"].glob("msg-*")
        bogus = msg.name[:-69] + "0" * 64 + ".json"
        (self.cloud["bob"] / bogus).write_bytes(b"bad")
        result = self.action("bob", "take")
        self.assertIn("SYNC_BLOCKED", self.err)
        self.assertNotIn(first, result)
        self.assertIn(other, result)

    def test_unverified_ack_cannot_report_success(self):
        mid = self.send()
        self.mirror("alice", "bob")
        self.action("bob", "status")
        ack, = self.cloud["bob"].glob("ack-*")
        (self.cloud["alice"] / ack.name).write_bytes(b"{}")
        self.assertEqual(self.send("--id", mid), mid)
        self.assertIn("SYNC_", self.err)
        self.assertIn("QUEUED", self.action("alice", "status", "--sent"))
        (self.base / "alice/state/alice/sync.json").write_bytes(b"{}")
        self.assertIn("UNCONFIRMED", self.action("alice", "status", "--sent"))

    def test_only_approved_files_and_bounded_payloads(self):
        for name in ("bad.", "con.txt", "a" * 121, "ä.txt"):
            attachment = self.base / name
            attachment.write_bytes(b"content")
            self.action("alice", "send", "--to", "bob", "--subject", "x", "--attach", attachment, body=b"x", code=1)
        self.action("alice", "send", "--to", "bob", "--subject", "x", body=b"a" * (8 * 1024**2), code=1)
        self.assertFalse(list(self.cloud["alice"].glob("msg-*")))
        self.assertEqual(self.action("alice", "status", "--sent"), "LOCAL\t0\n")

    def test_doctor_checks_bound_folder_and_refuses_other_participant(self):
        self.assertIn("OK\tSYNC_FOLDER", self.action("bob", "doctor"))
        self.run_cli("bob", "status", "--self", "alice", code=1)
        self.run_cli("bob", "init", "--participants", "alice", "bob", code=1)
        (self.cloud["bob"] / "manifest.json").write_bytes(b"{}")
        self.assertIn("FAIL\tSYNC_FOLDER", self.action("bob", "doctor", code=1))

    def test_ack_repair_does_not_confirm_a_lost_local_payload(self):
        mid = self.send()
        self.mirror("alice", "bob")
        self.watch("bob")
        ack, = self.cloud["bob"].glob("ack-*")
        ack.unlink()
        (self.base / "bob/inboxes/bob" / (mid + ".md")).write_bytes(b"damaged")
        self.action("bob", "status")
        self.assertIn("SYNC_BLOCKED", self.err)
        self.assertFalse(ack.exists())
        self.assertNotIn("FULL", self.action("bob", "check", "--read"))

    def test_concurrent_reconciliation_is_pending_and_queue_survives(self):
        from mailbox_store import lock
        with lock(self.base / "alice"):
            mid = self.send()
            self.assertIn("SYNC_PENDING", self.err)
            self.assertNotIn("SYNC_BLOCKED", self.err)
            self.assertIn("QUEUED", self.action("alice", "status", "--sent"))
        self.watch("alice")
        self.mirror("alice", "bob")
        self.assertIn(mid, self.action("bob", "take"))

    def test_conflict_copy_blocks_only_the_named_route(self):
        mid = self.send()
        self.mirror("alice", "bob")
        msg, = self.cloud["bob"].glob("msg-*")
        conflict = msg.with_name(msg.stem + " (conflicted copy).json")
        shutil.copy(msg, conflict)
        self.assertEqual(self.watch("bob"), "")
        self.assertIn("SYNC_BLOCKED", self.err)
        self.assertFalse(list(self.cloud["bob"].glob("ack-*")))
        conflict.unlink()
        self.assertIn(mid, self.action("bob", "take"))

    def test_interruption_after_log_or_ledger_installs_with_no_premature_notice(self):
        import mailbox_sync
        original = mailbox_sync.atomic
        for location in ("MESSAGE_LOG.md", "sync.json"):
            mid = self.send()
            self.mirror("alice", "bob")
            def interrupt(path, data):
                original(path, data)
                if path.name == location:
                    raise InterruptedError("disk unavailable")
            with patch.object(mailbox_sync, "atomic", interrupt):
                self.assertEqual(self.watch("bob"), "")
                self.assertIn("SYNC_PENDING", self.err)
            self.assertIn("INBOX_CHANGED", self.watch("bob"))
            self.assertEqual(self.action("bob", "take").count("NEW\t"), 1)
            self.assertEqual(self.watch("bob"), "")
            self.assertIn(mid, (self.base / "bob/inboxes/bob/MESSAGE_LOG.md").read_text())

    def test_fault_before_ack_and_confirmation_save_replays_exactly_once(self):
        import mailbox_sync
        mid = self.send()
        self.mirror("alice", "bob")
        with patch.object(mailbox_sync, "publish", side_effect=OSError("disk full")):
            self.assertIn(mid, self.action("bob", "take"))
        self.assertFalse(list(self.cloud["bob"].glob("ack-*")))
        self.assertEqual(self.watch("bob"), "")
        self.mirror("bob", "alice")
        with patch.object(mailbox_sync, "atomic", side_effect=OSError("no space")):
            self.assertIn("QUEUED", self.action("alice", "status"))
        self.assertIn("QUEUED", self.action("alice", "status", "--sent"))
        self.action("alice", "check")
        self.assertIn("IMPORTED", self.action("alice", "status", "--sent"))
        self.assertNotIn(mid, self.action("bob", "take"))

    def test_wrong_recipient_or_client_rejected_even_with_correct_record_digest(self):
        self.send()
        msg, = self.cloud["alice"].glob("msg-*")
        for field in ("client", "exchange", "recipient", "format"):
            data = encode(dict(json.loads(msg.read_bytes()), **{field: "unknown"}))
            other = self.cloud["bob"] / (msg.name[:-69] + digest(data) + ".json")
            other.write_bytes(data)
            self.assertEqual(self.watch("bob"), "")
            self.assertIn("SYNC_BLOCKED", self.err)
            self.assertFalse(list(self.cloud["bob"].glob("ack-*")))
            other.unlink()

    def test_slow_provider_never_holds_participant_lock(self):
        import mailbox_sync
        from mailbox_store import lock
        read = mailbox_sync.read_record
        self.send()
        self.mirror("alice", "bob")
        seen = []
        def check_lock(folder, name, limit):
            with lock(self.base / "bob/state/bob"):
                seen.append(name)
            return read(folder, name, limit)
        with patch.object(mailbox_sync, "read_record", check_lock):
            self.assertIn("INBOX_CHANGED", self.watch("bob"))
        self.assertTrue(any(name.startswith("msg-") for name in seen))

    def test_quiet_watcher_checks_only_metadata_and_rechecks_after_silent_changes(self):
        import mailbox_sync
        from mailbox_store import Store, configuration
        self.send()
        self.mirror("alice", "bob")
        root = self.base / "bob"
        store = Store(root, "bob", configuration(root))
        with patch.object(mailbox_sync.time, "monotonic", return_value=100):
            mailbox_sync.watcher_sync(store)
            mailbox_sync.watcher_sync(store)
            with patch.object(mailbox_sync, "inventory", side_effect=AssertionError):
                for _ in range(5):
                    mailbox_sync.watcher_sync(store)
        with patch.object(mailbox_sync, "read_record", side_effect=AssertionError):
            mailbox_sync.watcher_sync(store)
        msg, = self.cloud["bob"].glob("msg-*")
        msg.write_bytes(b"changed")
        self.watch("bob")
        self.assertIn("SYNC_BLOCKED", self.err)


    def test_batch_catchup_uses_one_log_replacement_and_bounds_check_with_final_replies(self):
        import mailbox_sync
        ids = [self.send(body=b"x" * 1150) for _ in range(11)]
        self.mirror("alice", "bob")
        log = self.base / "bob/inboxes/bob/MESSAGE_LOG.md"
        with patch.object(mailbox_sync, "atomic", wraps=mailbox_sync.atomic) as writes:
            self.assertIn("NEW\t11", self.action("bob", "check"))
        self.assertEqual(len([c for c in writes.call_args_list if c.args[0] == log]), 1)
        for mid in ids:
            self.action("bob", "reply", mid, "--complete", body=b"done")
        for _ in range(10):
            self.send(body=b"z" * 890)
        self.mirror("alice", "bob")
        output = self.action("bob", "check", "--read")
        self.assertIn("FINAL_REPLY", output)
        self.assertLessEqual(len(output.encode()), 8192)
        self.assertEqual(self.action("bob", "status", "--limit", 40).count("FINAL_REPLY"), 11)


    def test_dotfile_attachment_survives_provider_that_ignores_all_hidden_names(self):
        source = self.base / ".gitignore"
        source.write_bytes(b"dist/\n")
        mid = self.send("--attach", source)
        self.assertTrue(all(not path.name.startswith(".") and path.suffix == ".json"
                            for path in self.cloud["alice"].iterdir()))
        self.mirror("alice", "bob")
        self.assertIn(mid, self.action("bob", "take"))
        received = self.base / "bob/inboxes/bob" / (mid + "-.gitignore")
        self.assertEqual(received.read_bytes(), source.read_bytes())
