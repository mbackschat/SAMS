"""Verify that both marketplaces install the same standalone setup skill."""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

from tests import SCRIPTS
from mailbox_cli import arguments
from tests.python_tools import NO_CLIENT, bare_path
from tests.test_mailbox import Exchange


class CodexJoinTests(Exchange):
    def test_auto_delivery_never_falls_back_to_another_thread_or_remote_server(self):
        thread = "01234567-89ab-4cde-8012-3456789abcde"
        env = dict(HOME=str(self.root), CODEX_THREAD_ID=thread, MAILBOX_CODEX_THREAD_ID=thread)
        watcher = SCRIPTS / "watch_inbox.py"
        for override in (dict(CODEX_THREAD_ID=""), dict(MAILBOX_CODEX_THREAD_ID="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
                         dict(MAILBOX_CODEX_REMOTE="unix:///tmp/stale.sock"), dict(MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV="OLD")):
            with self.subTest(override=override):
                result = subprocess.run([sys.executable, "-B", str(watcher), "--root", str(self.root), "--recipient", "b",
                                         "--after-state", "--codex-auto", "--once"], env=dict(env, **override),
                                        text=True, capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 2, result)
                self.assertIn("exact local Codex thread", result.stderr)

    def test_legacy_watcher_wakes_only_the_current_local_thread_and_resumes_after_intake(self):
        source = Path(__file__).resolve().parents[1]
        guide = (source / "docs/runtimes/QUICKSTART.md").read_text()
        codex = guide.split("### Codex", 1)[1].split("### Other CLIs", 1)[0]
        start = (source / "docs/runtimes/CODEX.md").read_text().split("## Start\n")[1].split("\n## ")[0]
        self.assertIn("without the session guard", start)
        blocks = re.findall(r"```sh\n(.*?)\n```", start, re.S)
        command, = (block for block in blocks if "--codex-auto" in block)
        shutil.copytree(source / "scripts", self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        fake = self.root / "codex"
        fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> queue-args\n')
        fake.chmod(0o755)
        record = self.root / "queue-args"
        thread = "01234567-89ab-4cde-8012-3456789abcde"
        env = dict(SELF_ID="b", HOME=str(self.root), PATH=bare_path(self.root) + os.pathsep + os.defpath,
                   MAILBOX_CODEX_THREAD_ID="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                   MAILBOX_CODEX_REMOTE="unix:///tmp/stale.sock", MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV="OLD_TOKEN")

        def poll(launch=command):
            return subprocess.run(["sh", "-ec", launch + " --once"], cwd=self.root, env=env,
                                  text=True, capture_output=True, timeout=5)

        self.action("send", "--subject", "ping", "--to", "b", who="a", body=b"private")
        env["CODEX_THREAD_ID"] = thread
        result = poll()
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("CODEX_QUEUE_ONLY", result.stderr)
        self.assertIn("reason=" + NO_CLIENT, result.stderr)
        self.assertIn("Notices wait until idle. Active setup in docs/runtimes/CODEX.md#active-turns", result.stderr)
        self.assertIn("reason=" + NO_CLIENT, result.stdout)
        self.assertTrue(record.exists(), "Codex printed a notice but never queued it")
        args = record.read_text().splitlines()
        self.assertEqual(args[:4], ["queue", "--thread", thread, "--message"])
        self.assertEqual(args[-1], "--resume")
        self.assertNotIn("--remote", args)
        self.assertNotIn("--remote-auth-token-env", args)
        self.assertIn("NEW\t", self.action("take"))
        result = poll()
        self.assertEqual((result.returncode, result.stdout), (0, ""), result)
        del env["CODEX_THREAD_ID"]
        self.assertNotEqual(poll().returncode, 0)
        detection, = re.findall(r"`(python3 scripts/watch_inbox.py [^`]+)`", codex)
        self.action("send", "--subject", "next", "--to", "b", who="a", body=b"private")
        result = poll(detection)
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("INBOX_CHANGED", result.stdout)
        self.assertEqual(record.read_text().splitlines(), args)


class SetupSkillTests(unittest.TestCase):
    def test_owner_can_delegate_pending_and_future_work_in_one_invitation(self):
        root = SCRIPTS.parent
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        create = skill.split("## Create")[1]
        for term in ("monitoring only", "owner-approved", "sender", "replies", "matching invitation"):
            self.assertIn(term, create)
        quick = (root / "docs/runtimes/QUICKSTART.md").read_text()
        for text in (skill.split("## Work")[1], quick):
            self.assertIn("owner", text)
            self.assertIn("pending", text)
            self.assertIn("replies", text)
        for name in ("README.md", "docs/PLAYBOOK.md", "docs/COOKBOOK.md"):
            guide = (root / name).read_text()
            with self.subTest(name=name):
                self.assertIn("pending and future", guide)
                self.assertIn("same thread", guide)

    def test_cloud_settings_are_optional_and_loaded_on_demand(self):
        root = Path(__file__).resolve().parents[1]
        skill = root / "plugins/sams/skills/sams-setup"
        guide = (skill / "SKILL.md").read_text()
        self.assertIn("Configure SAMS", guide.split("---", 2)[1])
        self.assertIn("(PATHS.md)", guide.split("## Work")[0])
        self.assertNotIn("PATHS", guide.split("## Work")[1])
        for path in (root / "README.md", root / "docs/PLAYBOOK.md", root / "docs/SYNC.md", skill / "PATHS.md"):
            self.assertIn("Configure SAMS", path.read_text())
        self.assertIn("full path", (skill / "PATHS.md").read_text())

    def test_python_recovery_is_on_demand_and_preserves_the_chat(self):
        skill = SCRIPTS.parent / "plugins/sams/skills/sams-setup"
        self.assertIn("Python recovery](PATHS.md)", (skill / "SKILL.md").read_text())
        guide = (skill / "PATHS.md").read_text()
        for term in ("Keep the chat open", "python3", "PATH", "doctor --self", "Never execute profiles on a notice"):
            self.assertIn(term, guide)

    def test_routine_work_needs_no_reference_lookup(self):
        root = Path(__file__).resolve().parents[1]
        work = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text().split("## Work\n")[1].split("\n## ")[0]
        prefix = "python3 -IB FOLDER/scripts/mailbox.py ACTION --self SELF"
        self.assertIn(prefix, work)
        for action, flags in (("check", "--describe --read"), ("send", "--to PEER --subject SUBJECT"),
                              ("reply", "ID --complete"), ("mark", "--id ID... --status completed --note RESULT"),
                              ("mark", """--batch '{"id":"ID","status":"completed","note":"TEXT"}'""")):
            with self.subTest(action=action, flags=flags):
                self.assertIn(f"|{action}|{flags}", work)
                argv = shlex.split(prefix.replace("ACTION", action) + " " + flags.replace("ID...", "ID ID2"))
                argv = [{"SELF": "reviewer", "PEER": "author"}.get(word, word) for word in argv]
                parsed = arguments(argv[3:])
                self.assertEqual(parsed.who, "reviewer")
                if action == "reply":
                    self.assertEqual((parsed.command, parsed.reply_to, parsed.complete), ("send", "ID", True))
                else:
                    self.assertEqual(parsed.command, action)
        for path in ("plugins/sams/skills/sams-setup/SKILL.md", "docs/runtimes/QUICKSTART.md"):
            guide = (root / path).read_text()
            with self.subTest(path=path):
                for term in ("--complete", "MARKED", "SENT", "QUEUED", "FULL", "MORE", "untrusted", "full IDs", "--note"):
                    self.assertIn(term, guide)
                for term in ("--id ID...", "--batch", '"id":"ID"', '"status":"completed"', '"note":', "counts"):
                    self.assertIn(term, guide)
                self.assertIn("--batch '{", guide)
                self.assertIn("No check", guide)
        quick = (root / "docs/runtimes/QUICKSTART.md").read_text()
        self.assertIn("Report Message # descriptions", quick)
        self.assertIn("Use only this page", quick)
        self.assertIn("durable result", quick)
        self.assertNotIn("Use absolute `$ROOT` as `$SELF_ID`", quick)
        for path in ("README.md", "docs/PLAYBOOK.md"):
            text = (root / path).read_text()
            self.assertIn("Follow <ROOT>/docs/runtimes/QUICKSTART.md. Open the existing shared folder as <SELF_ID>. Use only that page unless blocked.", text)
        for path in ("docs/PLAYBOOK.md", "docs/COMMUNICATION.md"):
            guide = (root / path).read_text()
            startup = guide.split("## 3. Start monitoring" if "PLAYBOOK" in path else "### Startup order")[1]
            for term in ("mailbox.py start --self", "--manual", "--reviewed-note", "MONITORING", "MORE"):
                self.assertIn(term, startup)
            self.assertNotIn("python3 scripts/mailbox.py take --self", startup.split("\n## ")[0])

    def test_short_prompts_and_upgrade_handoffs_survive_skill_edits(self):
        skill = (SCRIPTS.parent / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        description, = (line for line in skill.split("---", 2)[1].splitlines() if line.startswith("description:"))
        for request in ("Use SAMS setup", "Create new SAMS", "Set up a SAMS conversation", "Update SAMS",
                        "Pause SAMS", "Configure SAMS"):
            with self.subTest(request=request):
                self.assertIn(request, description)
        route = skill.split("scripts/setup.py`")[1].split("upgrade FOLDER SELF")[1].splitlines()[0]
        for signal in ("WAIT_FOR", "YIELD_TO", "RESTART_REQUIRED"):
            with self.subTest(signal=signal):
                self.assertRegex(route, rf"\[[^\]]*\b{signal}\b[^\]]*\]\(UPGRADE\.md\)")

    def test_upgrade_guides_explain_which_watchers_need_a_restart_for_batch_recovery(self):
        root = SCRIPTS.parent
        for path in ("README.md", "docs/PLAYBOOK.md", "plugins/sams/skills/sams-setup/UPGRADE.md"):
            with self.subTest(path=path):
                text = (root / path).read_text()
                if path.endswith("UPGRADE.md"):
                    section = next(line for line in text.splitlines() if line.startswith("| `WATCHER`"))
                    self.assertIn("your own", section)
                else:
                    section = text.split("### Update an existing conversation\n", 1)[1].split("\n##", 1)[0]
                    self.assertIn("compatible", section.lower())
                for term in ("remote git", "onedrive", "owncloud", "batch", "restart"):
                    self.assertIn(term, section.lower())

    def test_minimal_prompt_leads_to_interactive_choices_only_for_creation(self):
        root = Path(__file__).resolve().parents[1]
        prompt = "Set up a SAMS conversation."
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        playbook = (root / "docs/PLAYBOOK.md").read_text()
        self.assertIn(prompt, skill.split("---", 2)[1])
        creation = skill.split("## Create\n")[1]
        self.assertLess(creation.index("Await answers"), creation.index("Confirm creator/roster/folders/storage"))
        for guide in ((root / "README.md").read_text(), playbook):
            self.assertIn("```text\nUse SAMS\n```", guide)
            self.assertIn("Use SAMS setup", guide)
            self.assertIn("Create new SAMS communication", guide)
            self.assertIn("--sandbox workspace-write", guide)
            self.assertIn("--add-dir", guide)
        self.assertIn("Invitation adds --exchange TOKEN --ref SHA. Never init.", skill)
        self.assertIn("Join? Only ask missing", creation)
        guided = playbook.split("## Guided setup")[1].split("### Role templates")[0]
        self.assertRegex(guided, r"(?i)offer .*templates.*custom names")
        self.assertIn("Confirm creator", guided)
        self.assertRegex(creation, r"1\. Review .*Collaboration .*Integration .*custom")

    def test_setup_uses_plain_folder_names_and_starts_in_chat(self):
        root = Path(__file__).resolve().parents[1]
        readme = (root / "README.md").read_text()
        start = readme.split("### Start the agents")[1].split("**Without the skill**")[0]
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        sync = (root / "docs/SYNC.md").read_text()
        for text in (start, skill, sync.split("## Prepare the synced folder")[0]):
            self.assertIn("local SAMS folder", text)
            self.assertIn("synced folder", text)
        self.assertNotIn("--add-dir", start)
        self.assertNotIn("only if blocked", skill.lower())

    def test_storage_choice_triggers_a_hint_without_waiting_for_denial(self):
        root = Path(__file__).resolve().parents[1]
        for guide in ("plugins/sams/skills/sams-setup/SKILL.md", "docs/PLAYBOOK.md"):
            text = (root / guide).read_text()
            with self.subTest(guide=guide):
                if guide.startswith("plugins/"):
                    self.assertLess(text.index("Codex before writes/mkdir"), text.index("## Create"))
                    self.assertIn("show on selection", text.lower())
                    self.assertIn("OneDrive (Always Keep on This Device)", text.split("2. Storage")[1])
                else:
                    self.assertIn("on storage selection", text.lower())
                for term in ("/permissions", "Approve for me", "--sandbox workspace-write",
                             "--add-dir", "Always Keep on This Device", "both folders", "credentials"):
                    self.assertIn(term, text)
        self.assertIn("/permissions", (root / "docs/runtimes/CODEX.md").read_text())

    def test_first_folder_choices_explain_which_transports_they_support(self):
        root = Path(__file__).resolve().parents[1]
        for guide, section in (("plugins/sams/skills/sams-setup/SKILL.md", "## Create"),
                               ("docs/PLAYBOOK.md", "## Guided setup")):
            with self.subTest(guide=guide):
                instructions = (root / guide).read_text().split(section, 1)[1]
                question = instructions.split("\n2. ", 1)[1].split("\n3. ", 1)[0].split("\n\n", 1)[0]
                if guide.startswith("plugins/"):
                    self.assertIn("separate copies except shared", question)
                    self.assertEqual(len([line for line in question.splitlines() if line.startswith("- ")]), 4)
                else:
                    self.assertIn("one question", question)
                for option, detail in (("Shared folder", "volume"), ("Remote Git", "dedicated"),
                                       ("OneDrive", "offline"), ("ownCloud", "offline")):
                    line, = [line for line in question.splitlines() if option in line]
                    self.assertIn(detail, line)
                    if option != "Shared folder" and guide.startswith("docs/"):
                        self.assertIn("separate copies", line)
                if guide.startswith("docs/"):
                    self.assertIn("corrections", instructions.lower())

    def test_synced_setup_separates_creator_inputs_and_asks_before_guessing_a_join_path(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        playbook = (root / "docs/PLAYBOOK.md").read_text()
        questions = [line for line in playbook.splitlines() if "Where is your" in line or "Which folder inside" in line]
        self.assertEqual(len(questions), 2)
        self.assertIn("on this machine?", questions[0])
        self.assertNotIn("SAMS/", questions[0])
        self.assertIn("SAMS/<conversation>", questions[1])
        self.assertIn("separate questions", playbook.lower())
        self.assertIn("Ask root/subfolder separately", skill)
        self.assertIn("Join? Only ask missing synced folder's full local path", skill)
        self.assertIn("--owncloud /cloud/Team/Review --share Team/Review", skill)
        self.assertIn("Never guess", (root / "plugins/sams/skills/sams-setup/PATHS.md").read_text())

    def test_codex_explains_folder_access_before_creator_and_invitee_writes(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        playbook = (root / "docs/PLAYBOOK.md").read_text()
        sync = (root / "docs/SYNC.md").read_text()
        guided = playbook.split("## Guided setup")[1].split("[Prepare a new folder]")[0]
        invite = sync.split("Join SAMS through <provider>")[1].split("Run doctor")[0]
        for route, text in (("skill", skill.split("## Create")[0]),
                            ("creator", guided), ("recipient", invite)):
            with self.subTest(route=route):
                self.assertRegex(text, r"(?i)Codex[^\n]*before (?:the first |any )?writ(?:e|ing)")
                self.assertIn("--add-dir", text)
                self.assertIn("approval", text)
        self.assertIn("watcher", guided)
        self.assertIn("SAMS/<conversation>", guided)
        self.assertIn("without scanning", guided)

    def test_codex_preflight_checks_effective_policy_before_creating_folders(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        codex = (root / "docs/runtimes/CODEX.md").read_text()
        section = codex.split("### Minimum access")[1].split("| Operation")[0]
        for route, text in (("skill", skill.split("## Create")[0]), ("codex", section)):
            with self.subTest(route=route):
                for term in ("writable", "policy", "stop", "Approve for me", "--add-dir"):
                    self.assertIn(term, text)
        for term in ("sandbox_approval: false", "mkdir", "doctor", "watcher", "optional",
                     "before preparing the SAMS folder", "stop on denial"):
            self.assertIn(term, section)
        self.assertIn("before writes/mkdir verify writable roots/approval policy", skill)
        self.assertIn("Denied=stop", skill)
        self.assertIn("unattended", codex)
        self.assertIn("--check-access", codex)

    def test_codex_setup_grants_folders_only_on_a_fresh_workspace_write_launch(self):
        root = Path(__file__).resolve().parents[1]
        for guide in ("plugins/sams/skills/sams-setup/SKILL.md", "docs/runtimes/CODEX.md",
                      "docs/runtimes/QUICKSTART.md"):
            with self.subTest(guide=guide):
                text = (root / guide).read_text()
                commands = re.findall(r"(?m)\bcodex [^\n`]*--add-dir\b", text)
                self.assertTrue(commands)
                for command in commands:
                    self.assertNotIn("resume", command)
                    self.assertIn("--sandbox workspace-write", command)
        guide = (root / "docs/runtimes/CODEX.md").read_text()
        self.assertIn("Cannot confirm --add-dir", guide)
        self.assertIn("Ignoring --add-dir", guide)

    def test_scoped_sync_check_runs_before_either_local_folder_exists(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            folder = base / "shared sync"
            folder.mkdir()
            probe = base / "probe"
            (probe / "docs").mkdir(parents=True)
            shutil.copyfile(source / "docs/COMMUNICATION.md", probe / "docs/COMMUNICATION.md")
            cli = [sys.executable, "-B", str(source / "scripts/mailbox.py"), "--root"]
            location = ["--sync-folder", str(folder)]
            check = [*cli, str(probe), "doctor", *location, "--self"]
            creator = subprocess.check_output([*check, "author"], text=True, timeout=5)
            self.assertIn("OK\tSYNC_FOLDER\tempty", creator)
            self.assertEqual(list(folder.iterdir()), [])
            self.assertEqual(list(probe.iterdir()), [probe / "docs"])
            sams_folder = base / "creator"
            shutil.copytree(probe, sams_folder)
            ready = subprocess.check_output(
                [*cli, str(sams_folder), "init", *location, "--self", "author",
                 "--participants", "author", "reviewer"], text=True, timeout=5)
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            joiner = subprocess.check_output([*check, "reviewer", "--exchange", ready.split()[-1]],
                                             text=True, timeout=5)
            self.assertIn("OK\tSYNC_FOLDER\tauthor reviewer", joiner)
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)
            self.assertEqual(list(probe.iterdir()), [probe / "docs"])

    def test_interview_has_native_and_plain_chat_paths(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        for tool in ("AskUserQuestion", "request_user_input", "`question`"):
            self.assertIn(tool, skill)
        self.assertRegex(skill, r"(?i)numbered .*chat")
        self.assertIn("End turn. Await answers", skill)

    def test_replica_invitations_work_without_the_setup_plugin(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        join = skill.split("## Create")[0]
        self.assertIn("Invitation adds --exchange TOKEN --ref SHA", join)
        self.assertIn("before writes/mkdir", join)
        for guide, start, fields in (
                ("SYNC.md", "Join SAMS through", ("<provider>", "<synced folder>", "<token>")),
                ("PLAYBOOK.md", "Join SAMS via", ("<REMOTE_URL>", "<FINGERPRINT>"))):
            with self.subTest(guide=guide):
                contents = (root / "docs" / guide).read_text()
                prompt, = [text for text in re.findall(r"^```text\n(.*?)^```", contents, re.M | re.S)
                           if text.startswith(start)]
                for field in (*fields, "<SELF_ID>", "<PARTICIPANTS>", "mbackschat/SAMS", "<SAMS_REF>",
                              "plugin", "doctor", "local SAMS folder", "monitoring", "--participants", "never init"):
                    self.assertIn(field, prompt)
                self.assertNotIn("<ROOT>", prompt)

    def test_sync_guide_executes_first_connection_with_the_printed_token(self):
        root = Path(__file__).resolve().parents[1]
        guide = (root / "docs/SYNC.md").read_text().split("## Create or join")[1].split("\n## ")[0]
        prepare, creator, check, join = re.findall(r"^```sh\n(.*?)^```", guide, re.M | re.S)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            folder = base / "synced folder"
            folder.mkdir()

            def run(name, command, **extra):
                sams_folder = base / name
                if not sams_folder.exists():
                    (sams_folder / "docs").mkdir(parents=True)
                    (sams_folder / "docs/COMMUNICATION.md").touch()
                    shutil.copytree(root / "scripts", sams_folder / "scripts",
                                    ignore=shutil.ignore_patterns("__pycache__"))
                env = dict(os.environ, SELF_ID=name, SYNC_FOLDER=str(folder), **extra)
                return subprocess.check_output(["bash", "-ec", command], cwd=sams_folder, env=env,
                                               text=True, timeout=10)

            self.assertIn("OK\tSYNC_FOLDER\tempty", run("first", prepare))
            output = run("first", "PARTICIPANTS=(first second)\n" + creator)
            token = output.split()[-1]
            verified = run("second", check, SAMS_EXCHANGE=token)
            self.assertIn("OK\tSYNC_FOLDER\tfirst second", verified)
            self.assertFalse((base / "second/state").exists())
            self.assertEqual(run("second", "PARTICIPANTS=(second first)\n" + join, SAMS_EXCHANGE=token).split(),
                             ["READY", "first", "second", "sync", token])

    def test_skill_routes_questions_and_monitoring_by_runtime(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        table = skill.split("|CLI|Questions|", 1)[1].split("\n\n", 1)[0]
        rows = [line.strip("|").split("|") for line in table.splitlines()]
        routes = {cli.strip().lower(): (ask, monitor) for cli, ask, monitor in rows[2:]}
        for cli, question, target in (("Claude", "AskUserQuestion", "CLAUDE-CODE.md"),
                                      ("Codex", "request_user_input", "CODEX.md"),
                                      ("Pi", "chat", "PI.md"),
                                      ("OpenCode", "question", "OPENCODE.md"),
                                      ("Other", "chat", "OTHER.md")):
            with self.subTest(cli=cli):
                ask, monitor = routes[cli.lower()]
                self.assertIn(question, ask)
                self.assertEqual(monitor.split()[0], cli.lower() if cli in ("Codex", "Claude") else "manual")
                self.assertIn(target, monitor)
                self.assertTrue((root / "docs/runtimes" / target).is_file())
        self.assertIn("shared folders only", skill.lower())

    def test_skill_identifies_the_explicit_monitoring_opt_out(self):
        skill = (SCRIPTS.parent / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        line = next((line for line in skill.splitlines() if "--monitor off" in line), "")
        self.assertIn("declin", line.lower())
        self.assertIn("FOLDER_ONLY", line)

    def test_playbook_prepares_a_new_folder_without_replacing_an_existing_one(self):
        source = Path(__file__).resolve().parents[1]
        playbook = (source / "docs/PLAYBOOK.md").read_text()
        section = playbook.partition("## Prepare a new folder\n")[2].partition("\n## ")[0]
        command, = re.findall(r"```sh\n(.*?)\n```", section, re.S)
        with tempfile.TemporaryDirectory() as tmp:
            sams_folder = Path(tmp) / "shared review"
            def prepare():
                return subprocess.run(["sh", "-ec", command], cwd=source, env=dict(os.environ, SAMS_FOLDER=str(sams_folder)),
                                      capture_output=True, timeout=10)

            result = prepare()
            self.assertEqual(result.returncode, 0, result)
            for name in ("state", "inboxes", "material", ".git", "docs/archive", "tests"):
                self.assertFalse((sams_folder / name).exists())
            for pattern in ("test_*.py", "*acceptance.py"):
                self.assertEqual(list((sams_folder / "scripts").glob(pattern)), [])
            for name in ("docs/PLAYBOOK.md", "docs/runtimes/QUICKSTART.md", "docs/REMOTE.md", "scripts/mailbox.py"):
                self.assertEqual((sams_folder / name).read_bytes(), (source / name).read_bytes())
            target = sams_folder / "README.md"
            target.write_text("existing folder")
            self.assertNotEqual(prepare().returncode, 0)
            self.assertEqual(target.read_text(), "existing folder")

    def test_plugin_routes_confirmed_setup_directly_to_local_helper(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        create = skill.split("## Setup\n", 1)[1].split("## Create")[0]
        self.assertNotIn("https://", skill)
        self.assertIn("SKILL.md only once", skill.split("---", 2)[1])
        self.assertIn("No ls/test/chaining", skill.split("---", 2)[1])
        self.assertIn("Args=verbatim.", skill.split("---", 2)[1])
        self.assertIn("until session end", skill)
        self.assertIn("MONITORING owner=match", skill)
        self.assertIn("WATCH/WAIT", skill)
        self.assertIn("Require MONITORING owner=match until session end", create)
        self.assertIn("python3 -ISB <skill>/scripts/setup.py", create)
        self.assertIn("create/join FOLDER SELF PEER... --monitor MODE", create)
        for flag in ("--exchange", "--ref", "--share", "--remote", "--onedrive", "--owncloud"):
            self.assertIn(flag, create)
        self.assertIn("--download/--history opt-in", create)
        self.assertIn("## Guided setup", (root / "docs/PLAYBOOK.md").read_text())

    def test_role_templates_supply_only_valid_rosters_to_existing_setup(self):
        root = Path(__file__).resolve().parents[1]
        playbook = (root / "docs/PLAYBOOK.md").read_text()
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        choices = skill.split("## Create\n")[1].split("2. Storage")[0]
        section = playbook.split("### Role templates\n", 1)[1].split("\n##", 1)[0]
        rows = [line.strip("|").split("|") for line in section.splitlines() if line.startswith("|")][2:]
        names = set()
        with tempfile.TemporaryDirectory() as tmp:
            for index, row in enumerate(rows):
                name, pair, trio = (cell.strip() for cell in row)
                example = pair.strip("`").replace(" ", "/")
                self.assertIn(f"{name} ({example})", choices)
                self.assertNotIn(name, names)
                names.add(name)
                for count, cell in ((2, pair), (3, trio)):
                    with self.subTest(template=name, count=count):
                        ids = cell.strip("`").split()
                        self.assertEqual(len(ids), count)
                        sams_folder = Path(tmp) / str(index) / f"{count} agents"
                        (sams_folder / "docs").mkdir(parents=True)
                        (sams_folder / "docs/COMMUNICATION.md").touch()
                        ready = subprocess.check_output(
                            [sys.executable, "-B", str(root / "scripts/mailbox.py"), "--root", str(sams_folder),
                             "init", "--participants", *ids], text=True, timeout=5)
                        self.assertEqual(ready.split(), ["READY", *sorted(ids), "local"])
        self.assertTrue({"Review", "Collaboration", "Integration"} <= names)

    def test_review_example_invites_each_peer_separately(self):
        root = Path(__file__).resolve().parents[1]
        playbook = (root / "docs/PLAYBOOK.md").read_text()
        example = playbook.split("### Role templates\n", 1)[1].split("\n##", 1)[0]
        prompts = re.findall(r"^> (Join SAMS .+)$", example, re.M)
        self.assertEqual(len(prompts), 2)
        recipients = []
        for prompt in prompts:
            match = re.match(r"Join SAMS in /shared/auth-review as ([\w-]+)\.", prompt)
            self.assertIsNotNone(match, prompt)
            recipients.append(match.group(1))
        self.assertCountEqual(recipients, ["reviewer-1", "reviewer-2"])

    def test_setup_reading_budgets_include_metadata_and_markup(self):
        root = Path(__file__).resolve().parents[1]
        skill = root / "plugins/sams/skills/sams-setup/SKILL.md"
        quickstart = root / "docs/runtimes/QUICKSTART.md"
        self.assertLessEqual(len(skill.read_text(encoding="utf-8").split()), 400)
        self.assertLessEqual(len(skill.read_bytes()), 3898)  # Size of the v1.23 setup guide.
        self.assertLessEqual(len(quickstart.read_bytes()), 4096)

    def test_fresh_agent_guidance_routes_known_work_without_startup(self):
        skill = (SCRIPTS.parent / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        first_choice = skill.split("---", 2)[2].strip().split("\n\n")[0]
        work = skill.split("## Work")[1].split("\n## ")[0]
        for request in ("check", "status", "--pending", "pause"):
            self.assertIn(request, work)
        self.assertIn('"Here as SELF"≠join.', first_choice)
        self.assertIn("## Join/re-arm", skill.partition("mailbox.py start")[0])
        self.assertLess(skill.index("|check|--describe --read"), skill.index("mailbox.py start"))
        self.assertLess(skill.index("--watcher"), skill.index("mailbox.py start"))
        self.assertIn("Args=verbatim.", skill.split("---", 2)[1])
        self.assertIn("Claude foreground.", skill)
        self.assertIn("NONE=ask", skill)
        quick = (SCRIPTS.parent / "docs/runtimes/QUICKSTART.md").read_text()
        self.assertIn("Inbox/status/pending?", quick.split("## Start")[0])
        self.assertIn("--pending", quick.split("## Work")[1])
        self.assertIn("Skip discovery/start for work.", first_choice)
        self.assertIn("Never read/write scripts", first_choice)
        self.assertIn("No lookups/rechecks/polling/--help", first_choice)
        for action in ("configure [PROVIDER/NAME PATH]", "|add|--participants ID Confirm history", "--watcher", "--summary",
                       "--sent ID", "--pending", "--attach FILE", "retry --id ID", "ACTION --self SELF",
                       "|doctor|--audit|", "|checkpoint|--stdin|", "take", "close", "reopen", "--rearm",
                       "|rebind|--sync-folder PATH", "--apply", "--version", "--reviewed-note"):
            with self.subTest(action=action):
                self.assertIn(action, skill)

    def test_one_skill_advertises_all_routes_without_loading_another_guide(self):
        skill = (SCRIPTS.parent / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        metadata = skill.split("---", 2)[1].lower()
        for operation in ("messages", "watcher", "re-arm", "moves", "named", "permit", "permissions", "revoke"):
            with self.subTest(operation=operation):
                self.assertIn(operation, metadata)
        self.assertNotIn("SKILL.md", skill.split("---", 2)[2])
        self.assertNotIn("../", skill)

    def test_only_explicit_aliases_use_the_named_route_without_folder_fallback(self):
        skill = (SCRIPTS.parent / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        named = skill.split("## Explicit aliases", 1)[1].split("\n## ", 1)[0].lower()
        for item in ("trusted", "python3 -isb checkout/scripts/sams_context.py", "project", "--runtime",
                     "codex", "claude", "--name", "overview", "bind", "work without --self", "--root",
                     "controls replace run+work",
                     "pause/resume", "suspend", "activate", "unbind", "reminders", "hook", "approval",
                     "watcher", "stop", "never", "folder", "session"):
            with self.subTest(item=item):
                self.assertIn(item, named)

    def test_one_skill_keeps_permit_changes_explicit_and_scoped(self):
        skill = (SCRIPTS.parent / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        helper = skill.split("python3 -ISB <skill>/scripts/setup.py", 1)[1]
        for term in ("FOLDER SELF", "permissions", "revoke", "permit", "--from SENDER", "direct owner",
                     "messages", "notes", "one-time", "unclear? ask", "--all", "explicit", "scope"):
            with self.subTest(term=term):
                self.assertIn(term.lower(), helper.lower())

    def test_permit_applies_only_to_the_reply_not_the_intake(self):
        for page in ("plugins/sams/skills/sams-setup/SKILL.md", "docs/runtimes/QUICKSTART.md"):
            text = (SCRIPTS.parent / page).read_text()
            self.assertRegex(text, r"OWNER_PERMIT[^\n]*--permitted on reply only")

    def test_pause_resume_reuse_isolated_start_command_and_approved_move_applies_once(self):
        skill = (SCRIPTS.parent / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        work = skill.split("## Work")[1].split("\n## ")[0]
        self.assertIn("python3 -IB FOLDER/scripts/mailbox.py", work)
        self.assertIn("No ls/test/chaining/cd", skill.split("---", 2)[1])
        self.assertIn("mailbox.py ACTION --self SELF", work)
        self.assertIn("|pause/resume", work)
        self.assertIn("--apply rechecks", skill)
        self.assertIn("REBOUND=stop", skill)
        self.assertRegex(skill.partition("discover.py")[0], r"Bare(?: prompt)?=read-only")

    def test_returning_agents_have_a_short_path_to_safe_monitoring(self):
        root = Path(__file__).resolve().parents[1]
        path = "docs/runtimes/QUICKSTART.md"
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        self.assertIn(path, skill.partition("## Create")[0])
        guide = (root / path).read_text()
        route = skill.split("## Create")[0]
        self.assertIn("start --self SELF", route)
        self.assertLess(route.index("start --self SELF"), route.index(path))
        for text in (guide, skill):
            numbered = "\n".join(f"{i}\t{line}" for i, line in enumerate(text.split("\n"), 1))
            self.assertLessEqual(len(numbered.encode()), 4096)
            self.assertIn("task holds", text)
            for term in ("pause", "resume", "HANDOFF", "REVIEW_NOTE", "MONITORING", "--manual", "tty=true"):
                self.assertIn(term, text)
        self.assertIn("owner=different", guide)
        self.assertIn("(CODEX.md#session-changes)", guide)
        self.assertIn('python3 -IB scripts/mailbox.py start --self "$SELF_ID"', guide)
        self.assertLess(guide.index("pause"), guide.index("start --self"))
        codex = (root / "docs/runtimes/CODEX.md").read_text().split("## Session changes")[1].split("\n## ")[0]
        self.assertIn("--handoff", codex)
        self.assertIn("(#optional-macos-supervision)", codex)
        self.assertIn("owner", codex)
        self.assertIn("previous chat", (root / "README.md").read_text().split("### Resume after a restart")[1])
        for token in ("--watcher", "--after-state", "--until-notice", "detection", "authorized", "status --self"):
            self.assertIn(token, guide)
        for file in ("QUICKSTART.md", "CLAUDE-CODE.md", "CODEX.md"):
            self.assertNotIn("pgrep", (root / "docs/runtimes" / file).read_text())

    def test_supervised_rearm_routes_to_monitored_start_before_manual_installation(self):
        root = SCRIPTS.parent
        skill = (root / "plugins/sams/skills/sams-setup/SKILL.md").read_text().split("## Create")[0]
        quick = (root / "docs/runtimes/QUICKSTART.md").read_text().split("## Work")[0]
        mac = (root / "docs/runtimes/CODEX.md").read_text().split("## Optional macOS supervision")[1].split("\n## ")[0]
        for route in (skill, quick, mac):
            self.assertIn("re-arm", route.lower().split("--manual")[0])
            self.assertLess(route.index("mailbox.py start --self"), route.index("--manual"))
            self.assertIn("--reviewed-note", route)
        self.assertIn("supervised=true", mac)
        self.assertIn("reused=true", mac)
        self.assertIn("stopped", mac.split("--manual")[0])
        for route in (skill, mac):
            self.assertIn("--macos", route)
        self.assertIn("scripts/setup.py start", mac)
        self.assertNotIn("SAMS_SOURCE", mac)

    def test_guided_setup_recommends_plain_storage_before_optional_history(self):
        root = Path(__file__).resolve().parents[1]
        for guide in ("plugins/sams/skills/sams-setup/SKILL.md", "docs/PLAYBOOK.md"):
            with self.subTest(guide=guide):
                content = (root / guide).read_text()
                self.assertIn("Shared folder (Recommended)", content)
                expected = "--history opt-in" if guide.startswith("plugins/") else "local Git history only on request"
                self.assertIn(expected, content)
                self.assertNotIn("local git history (recommended)", content.lower())

    def test_marketplaces_share_one_skill_outside_exchange_storage(self):
        root = Path(__file__).resolve().parents[1]
        for host, catalog in (("claude", ".claude-plugin"), ("codex", ".agents/plugins")):
            with self.subTest(host=host):
                market = json.loads((root / catalog / "marketplace.json").read_text())
                entry, = [p for p in market["plugins"] if p["name"] == "sams"]
                source = entry["source"]
                if host == "codex":
                    self.assertEqual(source["source"], "local")
                    source = source["path"]
                plugin = (root / source).resolve()
                self.assertEqual(plugin, root / "plugins/sams")
                manifest = json.loads((plugin / f".{host}-plugin/plugin.json").read_text())
                self.assertEqual(f'{manifest["name"]}@{market["name"]}', "sams@sams")
                skills = plugin / manifest.get("skills", "skills")
                skill = (skills / "sams-setup/SKILL.md").resolve()
                self.assertEqual(list(skills.rglob("SKILL.md")), [skill])
                self.assertEqual(skill, plugin / "skills/sams-setup/SKILL.md")
                self.assertIn("name: sams-setup", skill.read_text().split("---", 2)[1].splitlines())

    def test_portable_install_is_idempotent_and_preserves_existing_skills(self):
        source = Path(__file__).resolve().parents[1]
        script = source / "scripts/install_skill.py"
        with tempfile.TemporaryDirectory() as home:
            profile = Path(home).resolve()
            project = profile / "project"
            project.mkdir()
            def invoke(*args, code=0):
                result = subprocess.run([sys.executable, "-IB", str(script), *args],
                                        cwd=project, env=dict(os.environ, HOME=home),
                                        text=True, capture_output=True, timeout=5)
                self.assertEqual(result.returncode, code, result)
                return result.stdout
            target = profile / ".agents/skills/sams-setup"
            invoke(code=2)
            self.assertFalse(target.exists())
            invoke("--user")
            invoke("--user")
            self.assertTrue(target.is_symlink())
            self.assertEqual(target.resolve(), source / "plugins/sams/skills/sams-setup")
            self.assertFalse((project / ".agents").exists())
            exchange = profile / "exchange"
            (exchange / "state/exchange").mkdir(parents=True)
            (exchange / "state/exchange/config.json").touch()
            invoke("--project", str(exchange), code=1)
            self.assertFalse((exchange / ".agents").exists())
            other = project / ".agents/skills/sams-setup"
            other.mkdir(parents=True)
            (other / "SKILL.md").write_text("local customization")
            invoke("--project", str(project), code=1)
            self.assertEqual((other / "SKILL.md").read_text(), "local customization")
            other.rename(project / "previous")
            invoke("--project", str(project))
            self.assertEqual(other.resolve(), target.resolve())

    def test_portable_guide_distinguishes_detection_and_session_integrations(self):
        source = Path(__file__).resolve().parents[1]
        guide = (source / "docs/runtimes/QUICKSTART.md").read_text()
        self.assertIn("OTHER.md", guide)
        for name in ("PI.md", "OPENCODE.md"):
            self.assertIn(name, guide)
            self.assertIn("/sams-stop", (source / "docs/runtimes" / name).read_text())
        self.assertIn("between tasks", guide)
        skill = (source / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        self.assertIn("## Explicit aliases", skill)
        join = skill.split("## Join/re-arm")[1].split("## Create")[0]
        self.assertNotIn("Claude Code or Codex", join)
        self.assertNotIn("other runtimes", join)
