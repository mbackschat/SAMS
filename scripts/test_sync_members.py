"""Verify writer identity and append-only admissions on separate sync replicas."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mailbox_store import configuration, digest, encode
import mailbox_sync_members as members


class Membership(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.folder = self.directory("shared")
        self.a = self.directory("first")
        self.b = self.directory("second")

    def directory(self, name):
        path = self.base / name
        path.mkdir()
        return path

    def setup(self, root, who="a", token=None, folder=None):
        args = SimpleNamespace(command="join" if token else "init", who=who,
                               sync_folder=folder or self.folder, participants=["a", "b"],
                               exchange=token)
        return self.ready(members.setup, root, args)

    def ready(self, operation, *args):
        with redirect_stdout(StringIO()) as output:
            operation(*args)
        line = output.getvalue().strip().split("\t")
        self.assertEqual((line[0], line[-2]), ("READY", "sync"))
        return line[-1]

    def add(self, *ids):
        return self.ready(members.add, self.a, configuration(self.a), ids)

    def refresh(self, root, folder=None):
        return members.refresh(root, configuration(root), members.inventory(folder or self.folder))

    def test_setup_pins_identity_and_only_one_writer_can_claim_each_name(self):
        token = self.setup(self.a)
        self.assertEqual(token, digest((self.folder / "manifest.json").read_bytes()))
        self.assertEqual(token, self.setup(self.a))
        with self.assertRaises(ValueError):
            self.setup(self.b, "b", "0" * 64)
        self.assertFalse((self.b / "state").exists())
        self.assertEqual(token, self.setup(self.b, "b", token))
        self.assertEqual(token, self.setup(self.b, "b", token))
        with self.assertRaises(ValueError):
            self.setup(self.directory("duplicate"), "b", token)
        with self.assertRaises(ValueError):
            self.setup(self.b, "a", token)
        with self.assertRaises(ValueError):
            self.setup(self.directory("new"))
        with self.assertRaises(ValueError):
            members.add(self.b, configuration(self.b), ["c"])
        self.assertEqual(len(list(self.folder.iterdir())), 3)
        expected = {"a": configuration(self.a)["client"], "b": configuration(self.b)["client"]}
        self.assertEqual(self.refresh(self.a)[1:], (expected, []))

    def test_manifest_loss_or_substitution_never_reinitializes(self):
        token = self.setup(self.a)
        manifest = self.folder / "manifest.json"
        manifest.unlink()
        with self.assertRaises(OSError):
            self.refresh(self.a)
        with self.assertRaises(OSError):
            self.setup(self.a)
        with self.assertRaises(OSError):
            self.setup(self.b, "b", token)
        self.assertFalse(manifest.exists())
        manifest.write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.refresh(self.a)
        self.assertEqual(manifest.read_bytes(), b"{}")

    def test_offline_claim_collision_blocks_only_that_participant_even_after_restart(self):
        token = self.setup(self.a)
        other = self.base / "other replica"
        shutil.copytree(self.folder, other)
        self.setup(self.b, "b", token)
        self.setup(self.directory("racing"), "b", token, other)
        self.refresh(self.a)
        writer = next(p for p in other.glob("claim-*") if not (self.folder / p.name).exists())
        shutil.copy2(writer, self.folder)
        _, claims, issues = self.refresh(self.a)
        self.assertEqual(list(claims), ["a"])
        self.assertEqual(claims.blocked, {"b"})
        self.assertIn("SYNC_BLOCKED", issues[0])
        for path in self.folder.glob("claim-*"):
            if path.name != writer.name and json.loads(path.read_bytes())["who"] == "b":
                path.unlink()
        self.assertNotIn("b", self.refresh(self.a)[1])

    def test_gap_delays_new_routes_and_late_join_requires_the_approved_revision(self):
        original = self.setup(self.a)
        first = self.add("c")
        second = self.add("d")
        self.assertEqual(second, self.add("d"))
        self.assertEqual(second, self.setup(self.b, "b", original))
        late = self.directory("late")
        with self.assertRaises(ValueError):
            self.setup(late, "d", first)
        copy = self.base / "copy"
        shutil.copytree(self.folder, copy)
        path = next(copy.glob("roster-00000001-*"))
        saved = path.read_bytes()
        path.unlink()
        with self.assertRaises((ValueError, OSError)):
            self.setup(late, "d", second, copy)
        path.write_bytes(saved)
        self.assertEqual(second, self.setup(late, "d", second, copy))
        self.assertEqual(configuration(late)["initialParticipants"], ["a", "b"])
        self.assertEqual(configuration(late)["participants"], ["a", "b", "c", "d"])
        path.with_name("roster-00000001-" + "0"*64 + ".json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.refresh(late, copy)

    def test_gap_does_not_suspend_existing_routes(self):
        self.setup(self.b, "b", self.setup(self.a))
        self.add("c")
        self.add("d")
        path = next(self.folder.glob("roster-00000001-*"))
        data = path.read_bytes()
        path.unlink()
        cfg, claims, issues = self.refresh(self.b)
        self.assertEqual(cfg["participants"], ["a", "b"])
        self.assertEqual(set(claims), {"a", "b"})
        self.assertIn("SYNC_PENDING", issues[0])
        path.write_bytes(data)
        self.assertEqual(self.refresh(self.b)[0]["participants"], ["a", "b", "c", "d"])

    def test_edited_roster_cannot_remove_a_member_or_reassign_an_id(self):
        self.setup(self.b, "b", self.setup(self.a))
        self.add("c")
        path = next(self.folder.glob("roster-*"))
        record = json.loads(path.read_bytes())
        path.unlink()
        record["add"] = ["a"]
        forged = encode(record)
        path.with_name("roster-00000001-" + digest(forged) + ".json").write_bytes(forged)
        with self.assertRaises(ValueError):
            self.refresh(self.b)
        with self.assertRaises(ValueError):
            self.refresh(self.a)

    def test_pinned_revision_contents_are_verified_again_after_metadata_change(self):
        self.setup(self.b, "b", self.setup(self.a))
        self.add("c")
        self.refresh(self.b)
        path = next(self.folder.glob("roster-*"))
        path.write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.refresh(self.b)

    def test_torn_or_unavailable_declaration_does_not_authorize_an_import(self):
        self.setup(self.b, "b", self.setup(self.a))
        claim = next(self.folder.glob(members.claim_prefix("b") + "*"))
        saved = claim.read_bytes()
        claim.write_bytes(saved[:-1])
        _, claims, issues = self.refresh(self.a)
        self.assertNotIn("b", claims)
        self.assertIn("b", claims.blocked)
        self.assertIn("SYNC_PENDING", issues[0])
        claim.write_bytes(saved)
        self.assertIn("b", self.refresh(self.a)[1])
        claim.write_bytes(b"{}")
        _, claims, issues = self.refresh(self.a)
        self.assertNotIn("b", claims)
        self.assertIn("SYNC_BLOCKED", issues[0])

    def test_quiet_refresh_avoids_reopening_every_verified_claim_and_revision(self):
        self.setup(self.b, "b", self.setup(self.a))
        self.add("c")
        self.refresh(self.b)
        with patch.object(members, "read_record", wraps=members.read_record) as reads:
            _, claims, issues = self.refresh(self.b)
        self.assertEqual(set(claims), {"a", "b"})
        self.assertEqual(issues, [])
        self.assertEqual([call.args[1] for call in reads.call_args_list], ["manifest.json"])

    def test_conflict_copies_and_placeholders_never_act_as_valid_membership(self):
        self.setup(self.b, "b", self.setup(self.a))
        claim = next(self.folder.glob(members.claim_prefix("b") + "*"))
        conflict = claim.with_name(claim.stem + " (conflicted copy 2026-01-01).json")
        shutil.copyfile(claim, conflict)
        _, claims, issues = self.refresh(self.a)
        self.assertNotIn("b", claims)
        self.assertIn("SYNC_BLOCKED", issues[0])
        conflict.rename(claim.with_name(claim.name + ".ownCloud"))
        _, claims, issues = self.refresh(self.a)
        self.assertNotIn("b", claims)
        self.assertIn("SYNC_PENDING", issues[0])
        (self.folder / "claim-unrecognized.json").touch()
        self.assertTrue(any("SYNC_BLOCKED" in issue for issue in self.refresh(self.a)[2]))

    def test_invalid_new_id_reports_integrity_failure_and_preserves_previous_roster(self):
        self.setup(self.b, "b", self.setup(self.a))
        original = configuration(self.b)
        for values in (["bad/path"], [None], [["nested"]]):
            raw = members.addition(original, values)
            path = self.folder / ("roster-00000001-" + digest(raw) + ".json")
            path.write_bytes(raw)
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.refresh(self.b)
            path.unlink()
            self.assertEqual(original, configuration(self.b))

    def test_creator_does_not_issue_ready_if_a_competitor_publishes_during_add(self):
        self.setup(self.a)
        publish = members.publish

        def race(*args):
            publish(*args)
            (self.folder / ("roster-00000001-" + "0"*64 + ".json")).write_bytes(b"{}")

        with patch.object(members, "publish", race), self.assertRaises(ValueError):
            self.add("c")
        self.assertEqual(configuration(self.a)["participants"], ["a", "b"])

    def test_interrupted_join_verifies_creator_and_admission_before_claim(self):
        self.setup(self.a)
        token = self.add("c")
        for kind in ("claim", "roster"):
            for damage in ("missing", "changed"):
                with self.subTest(kind=kind, damage=damage):
                    folder = self.base / (kind + "-" + damage)
                    shutil.copytree(self.folder, folder)
                    root = self.directory(folder.name + "-folder")
                    with patch.object(members, "publish", side_effect=InterruptedError), self.assertRaises(InterruptedError):
                        self.setup(root, "c", token, folder)
                    original = configuration(root)
                    path = next(folder.glob(kind + "-*"))
                    if damage == "missing":
                        path.unlink()
                    else:
                        path.write_bytes(b"{}")
                    with self.assertRaises(ValueError):
                        self.setup(root, "c", token, folder)
                    self.assertEqual(configuration(root), original)
                    self.assertFalse(list(folder.glob(members.claim_prefix("c") + "*")))

    def test_interrupted_join_accepts_a_later_verified_addition(self):
        self.setup(self.a)
        token = self.add("c")
        with patch.object(members, "publish", side_effect=InterruptedError), self.assertRaises(InterruptedError):
            self.setup(self.b, "c", token)
        original = configuration(self.b)
        latest = self.add("d")
        self.assertEqual(latest, self.setup(self.b, "c", token))
        self.assertEqual(configuration(self.b)["client"], original["client"])

    def test_join_rechecks_creator_and_admission_after_publishing_claim(self):
        self.setup(self.a)
        token = self.add("c")
        publish = members.publish
        for kind in ("claim", "roster"):
            folder = self.base / kind
            shutil.copytree(self.folder, folder)
            path = next(folder.glob(kind + "-*"))
            saved = path.read_bytes()
            root = self.directory(folder.name + "-folder")

            def race(*args):
                publish(*args)
                path.unlink()

            with self.subTest(kind=kind):
                with patch.object(members, "publish", race), self.assertRaises(ValueError):
                    self.setup(root, "c", token, folder)
                self.assertFalse(configuration(root)["ready"])
                path.write_bytes(saved)
                self.assertEqual(token, self.setup(root, "c", token, folder))
                self.assertEqual(len(list(folder.glob(members.claim_prefix("c") + "*"))), 1)

    def test_interrupted_publications_retry_original_bytes(self):
        publish = members.publish

        def interrupt(*args):
            publish(*args)
            raise OSError("after exclusive move")

        with patch.object(members, "publish", interrupt), self.assertRaises(OSError):
            self.setup(self.a)
        client = configuration(self.a)["client"]
        token = self.setup(self.a)
        self.assertEqual(client, configuration(self.a)["client"])
        with patch.object(members, "publish", interrupt), self.assertRaises(OSError):
            self.setup(self.b, "b", token)
        client = configuration(self.b)["client"]
        self.setup(self.b, "b", token)
        self.assertEqual(client, configuration(self.b)["client"])
        with patch.object(members, "publish", interrupt), self.assertRaises(OSError):
            self.add("c")
        with self.assertRaises(ValueError):
            self.add("d")
        self.add("c")
        self.assertEqual(len(list(self.folder.glob("claim-*"))), 2)
        self.assertEqual(len(list(self.folder.glob("roster-*"))), 1)
