"""Exercise multiple conversations in the same project and disposable runtime profile."""

import json
from pathlib import Path
import shutil
import uuid

from test_session_context import ContextFixture
from test_mailbox import contents


class ConversationTests(ContextFixture):
    def setUp(self):
        super().setUp()
        self.first = self.root
        self.second = self.root.parent / "other" / self.root.name
        self.root = self.second
        (self.root / "docs").mkdir(parents=True)
        (self.root / "docs/PLAYBOOK.md").touch()
        (self.root / "docs/COMMUNICATION.md").touch()
        self.init()
        self.root = self.first

    def named(self, root, name, code=0, who="b"):
        return self.manage("bind", "claude", "--root", str(root), "--self", who, "--name", name, code=code)

    def test_scoped_reminders_preserve_old_binding_and_isolate_pauses(self):
        self.bind()
        registry = self.home / ".config/sams/contexts.json"
        records = json.loads(registry.read_bytes())
        records[0].pop("name", None)
        records[0].pop("generation", None)
        registry.write_text(json.dumps(records))
        self.named(self.second, "beta")
        self.assertIn(str(self.first), self.hook())
        self.assertIn(str(self.second), self.hook())
        self.manage("pause", code=1)
        self.manage("pause", "claude", "--name", "default")
        self.assertNotIn(str(self.first), self.hook())
        self.assertIn(str(self.second), self.hook())
        self.assertNotIn(str(self.second), self.hook(session_id=str(uuid.uuid4())))
        self.manage("unbind", "claude", "--name", "beta")
        self.assertIn("paused", self.hook())
        self.assertTrue(self.second.exists())

    def test_binding_conflicts_fail_closed(self):
        self.named(self.first, "alpha")
        self.named(self.second, "alpha", code=1)
        self.named(self.first, "beta", code=1, who="a")
        copy = self.root.parent / "copy"
        shutil.copytree(self.first, copy)
        self.named(copy, "beta", code=1)
        nested = self.first / "child"
        self.second.rename(nested)
        self.named(nested, "nested", code=1)
        self.named(self.first, "bad/name", code=2)
        alias = self.root.parent / "alias"
        alias.symlink_to(self.first)
        self.named(alias, "alias", code=1)

    def overview(self):
        return {r["name"]: r for r in json.loads(self.manage("overview"))}

    def test_overview_never_takes_repairs_or_replays_history(self):
        self.bind()
        self.named(self.second, "beta")
        self.action("send", "--subject", "secret", "--to", "b", who="a", body=b"secret")
        self.action("take")
        self.receipts.chmod(0)
        self.addCleanup(self.receipts.chmod, 0o600)
        transaction = self.second / "state/b/transaction.json"
        transaction.write_bytes(b"interrupted")
        before = contents(self.second)
        rows = self.overview()
        self.assertEqual(rows["default"]["pending"], 1)
        self.assertEqual(rows["default"]["blocked"], 0)
        self.assertEqual(rows["default"]["watcher"], "stopped")
        self.assertNotIn("secret", str(rows))
        self.assertEqual(rows["beta"]["state"], "recovery")
        self.assertIsNone(rows["beta"]["pending"])
        self.assertEqual(before, contents(self.second))
        self.second.rename(self.second.parent / "moved")
        self.assertEqual(self.overview()["beta"]["state"], "unavailable")
        self.assertIn(str(self.first), self.hook())
        self.env["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
        self.assertEqual(self.manage("overview").count("handoff"), 2)
        self.assertNotIn(str(self.first), self.manage("overview"))
        self.assertNotIn("beta", self.manage("overview"))
