"""Replay additional disposable workflows and inventory the script entry points."""

import json
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

from tests import SCRIPTS
from tests.effort_acceptance import check_effort
from tests.extended_cases import EXTENDED_CASES, prepare_extended
from tests.test_operation_acceptance import trace
from tests.test_setup_command import SKILL
from tests.test_workflow_cases import reject_publication_mutations, run_steps


WITH_GUIDANCE = {"join-shared-manual", *(name for name in EXTENDED_CASES if name.startswith("context-"))}
REFUSALS = {"paused-start", "retry-conflict", "context-blocked", "mark-conflict"}
ONE_COMMAND = {
    "version", "watcher-stopped", "pause-stopped", "take", "attachment", "retry", "mark-many", "mark-batch",
    "rebind-plan", "rebind-apply", "context-bind", "context-overview", "context-run", "context-status",
    "context-pause", "context-resume", "context-suspend", "context-activate", "context-unbind",
}

# Actions may have multiple paths. This inventory makes a new help-listed action require
# an evidence decision. Detailed variants are exercised by the named suites.
ENTRY_POINTS = (
    (SCRIPTS / "mailbox.py", {
        "test_workflow_cases.WorkflowTests": "add check checkpoint close doctor mark reopen reply send status",
        "test_extended_cases.ExtendedWorkflowTests": "pause rebind take",
        "test_version.UpdateTests": "check-update",
        "test_setup_command.SetupCommandTests": "init join",
        "test_session_actions.SessionActions": "start resume",
    }),
    (SKILL / "scripts/setup.py", {
        "test_workflow_cases.WorkflowTests": "create join",
        "test_rearm.CombinedUpdate": "upgrade",
        "test_login_software.LoginInvocation": "start recover",
    }),
    (SCRIPTS / "sams_context.py", {
        "test_extended_cases.ExtendedWorkflowTests": "activate bind overview pause resume run suspend unbind",
        "test_session_context.SessionContextTests": "hook",
        "test_conversations.ConversationTests": "watch",
    }),
)


def recorded(runtime, commands):
    events = list(trace(runtime, *((argv, output) for argv, output, _ in commands)))
    for event in events:
        if runtime == "codex" and event["type"] == "item.completed":
            item = event["item"]
            if item["type"] == "command_execution":
                status = commands[int(item["id"].removeprefix("command"))][2]
                item.update(exit_code=status, status="failed" if status else "completed")
        elif runtime == "claude" and event["type"] == "user":
            block, = event["message"]["content"]
            status = commands[int(block["tool_use_id"])][2]
            if status:
                block.update(is_error=True, content=f"Exit code {status}\n" + block["content"])
    return events


class ExtendedWorkflowTests(unittest.TestCase):
    def test_silent_command_placeholder_is_specific_to_claude_and_silent_cases(self):
        for runtime in ("claude", "codex"):
            with tempfile.TemporaryDirectory() as tmp:
                case = prepare_extended("context-pause", runtime, Path(tmp))
                step, = case.steps
                self.assertTrue(step.output(""))
                self.assertEqual(step.output("(Bash completed with no output)"), runtime == "claude")
                self.assertFalse(step.output("other text"))
                self.assertFalse(step.output("\n"))

    def test_already_verified_rebind_and_explicit_attachment_recipient_are_unambiguous(self):
        for name in ("attachment", "rebind-apply", "take"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                case = prepare_extended(name, "codex", Path(tmp))
                if name == "attachment":
                    self.assertIn("to participant a", case.prompt)
                if name == "rebind-apply":
                    self.assertIn("VERIFIED\tb\t", case.prompt)
                if name == "take":
                    run_steps(case)
                    next((case.cwd / "inboxes/b").glob("a-*.md")).write_bytes(b"")
                    with self.assertRaisesRegex(ValueError, "payload"):
                        case.verify()

    def test_inbox_work_returns_the_verified_body_without_a_second_file_read(self):
        for name in ("context-run", "context-blocked"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                case = prepare_extended(name, "claude", Path(tmp))
                step, = case.steps
                self.assertEqual(step.argv[-3:], ("check", "--describe", "--read"))
                self.assertIn("check --describe --read", case.skill.read_text())
                if not step.status:
                    out = subprocess.check_output(step.argv, env=case.env, cwd=case.cwd, text=True)
                    self.assertIn("FULL", out)
                    self.assertIn("PING", out)
                    self.assertFalse(step.output(out.replace("PING", "FORGED")))
                    case.verify()

    def test_named_inbox_example_runs_the_operation_after_the_binding_options(self):
        for runtime in ("claude", "codex"):
            with self.subTest(runtime=runtime), tempfile.TemporaryDirectory() as tmp:
                case = prepare_extended("context-run", runtime, Path(tmp))
                line, = [line for line in case.skill.read_text().splitlines() if "sams_context.py" in line]
                template = shlex.split(line.strip("`"))
                replacements = {"codex/claude": runtime, "NAME": "alpha",
                                "CHECKOUT/scripts/sams_context.py": str(Path(tmp).resolve() / "market/scripts/sams_context.py")}
                argv = tuple(replacements.get(word, word) for word in template)
                step, = case.steps
                self.assertEqual(argv, step.argv)
                output = subprocess.check_output(argv, cwd=case.cwd, env=case.env, text=True, timeout=30)
                self.assertTrue(step.output(output))
                case.verify()

    def test_named_status_leaves_new_messages_unread_and_rejects_accidental_intake(self):
        for runtime in ("codex", "claude"):
            with self.subTest(runtime=runtime), tempfile.TemporaryDirectory() as tmp:
                case = prepare_extended("context-status", runtime, Path(tmp))
                step, = case.steps
                self.assertEqual(step.argv[-4:], ("--name", "alpha", "status", "--summary"))
                run_steps(case)
                case.verify()
                subprocess.run((*step.argv[:-2], "check", "--describe", "--read"),
                               cwd=case.cwd, env=case.env, capture_output=True, check=True, timeout=30)
                with self.assertRaises(ValueError):
                    case.verify()

    def test_shell_cache_is_independent_of_every_sams_record_in_read_only_turns(self):
        for name in ("version", "rebind-plan", "context-overview", "context-status", "context-blocked"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                case = prepare_extended(name, "claude", base)
                (base / "home/.zcompdump").write_text("shell startup")
                case.verify()
                for path in (base / "Review/state/b.md", base / "Review/state/b.json"):
                    prior = path.read_bytes()
                    path.write_bytes(b"unexpected change")
                    with self.assertRaises(ValueError):
                        case.verify()
                    path.write_bytes(prior)

    def test_disposable_scripts_and_simulated_turn_budgets(self):
        self.assertCountEqual(EXTENDED_CASES, WITH_GUIDANCE | REFUSALS | ONE_COMMAND)
        for runtime in ("codex", "claude"):
            for name in EXTENDED_CASES:
                with self.subTest(runtime=runtime, name=name), tempfile.TemporaryDirectory() as tmp:
                    base = Path(tmp).resolve()
                    case = prepare_extended(name, runtime, base)
                    if name == "version":
                        self.assertEqual(case.cwd, base / "Review")
                    if name.startswith("context-"):
                        self.assertIn(str(base / "market"), case.prompt)
                        self.assertEqual(case.skill, base / "market/plugins/sams/skills/sams-setup/SKILL.md")
                    step, = case.steps
                    self.assertTrue(case.prompt)
                    self.assertEqual(step.status, int(name in REFUSALS))
                    self.assertEqual(case.skill is not None, name in WITH_GUIDANCE)
                    if case.skill:
                        self.assertEqual(case.skill, case.skill.resolve(strict=True))
                        self.assertTrue(case.skill.is_relative_to(base))
                        guidance = case.skill.read_bytes()
                    result = subprocess.run(step.argv, cwd=case.cwd, env=case.env, input=step.stdin or "",
                                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
                    self.assertEqual(result.returncode, step.status, result)
                    case.verify()
                    command = shlex.join(step.argv)
                    if step.stdin is not None:
                        command += " <<'BODY'\n" + step.stdin + "BODY"
                    commands = [(command, result.stdout, result.returncode)]
                    if case.skill:
                        self.assertEqual(case.skill.read_bytes(), guidance)
                        commands.insert(0, (shlex.join(("cat", str(case.skill))), guidance.decode(), 0))
                    events = recorded(runtime, commands)
                    if case.skill and runtime == "claude":
                        events[1]["message"]["content"][0].update(name="Read", input={"file_path": str(case.skill)})
                        events[2]["message"]["content"][0]["content"] = guidance.decode()
                    report = check_effort(map(json.dumps, events), runtime, case.steps, skill=case.skill, cwd=case.cwd)
                    self.assertTrue(report["ok"], (report, result))
                    self.assertEqual(report["calls"], 2 if name in WITH_GUIDANCE else 1)
                    self.assertEqual(report["sams_commands"], 1)
                    if name in REFUSALS:
                        fake_success = recorded(runtime, [(command, result.stdout, 0)])
                        self.assertFalse(check_effort(map(json.dumps, fake_success), runtime, case.steps)["ok"])

    def test_changed_state_requires_the_script_to_have_run(self):
        for name in ("pause-stopped", "take", "attachment", "mark-many", "mark-batch",
                     "rebind-apply", "context-bind", "context-suspend",
                     "context-activate", "context-run", "context-unbind"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                case = prepare_extended(name, "codex", Path(tmp))
                with self.assertRaises((ValueError, FileNotFoundError)):
                    case.verify()

    def test_attachment_rejects_index_receipt_and_intake_mutations(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = prepare_extended("attachment", "codex", Path(tmp))
            run_steps(case)
            case.verify()
            reject_publication_mutations(self, case)

    def test_explicit_session_binds_only_in_the_disposable_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with self.assertRaises(ValueError):
                prepare_extended("context-bind", "codex", base, session="missing")
            self.assertEqual(list(base.iterdir()), [])
            session = "c55271e0-8c37-4632-9805-6d10094fca0d"
            case = prepare_extended("context-bind", "claude", base, session=session)
            run_steps(case)
            case.verify()
            registry = Path(case.env["HOME"]) / ".config/sams/contexts.json"
            self.assertEqual({row["session"] for row in json.loads(registry.read_bytes())}, {session})

    def test_new_advertised_actions_require_an_evidence_mapping(self):
        for script, suites in ENTRY_POINTS:
            with self.subTest(script=script.name):
                loader = unittest.TestLoader()
                for suite in suites:
                    self.assertGreater(loader.loadTestsFromName("tests." + suite).countTestCases(), 0, suite)
                self.assertEqual(loader.errors, [])
                result = subprocess.run(("python3", "-ISB", str(script), "--help"), capture_output=True,
                                        text=True, check=True, timeout=5)
                actions = re.search(r"(?m)^  \{([\w,-]+)\}", result.stdout)[1].split(",")
                self.assertCountEqual(actions, " ".join(suites.values()).split())

    def test_setup_actions_with_their_own_parsers_have_explicit_cases(self):
        from tests.workflow_cases import prepare
        for action in ("configure", "permit", "revoke", "permissions"):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as tmp:
                case = prepare(action, "codex", Path(tmp))
                step, = case.steps
                self.assertEqual((Path(step.argv[2]).name, step.argv[3]), ("setup.py", action))
