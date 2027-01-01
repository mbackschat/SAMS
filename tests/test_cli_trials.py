"""Verify the live trial contract without starting a client, requiring accounts or charging usage."""

import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests import cli_trials
from tests.test_extended_cases import recorded
from tests.test_operation_acceptance import trace
from tests.test_workflow_cases import run_steps


SESSION = "c55271e0-8c37-4632-9805-6d10094fca0d"


def header(runtime):
    if runtime == "codex":
        return {"type": "thread.started", "thread_id": SESSION}
    return {"type": "system", "subtype": "init", "session_id": SESSION}


def exercise(trial):
    first = header(trial.runtime)
    trial.on_start(first)
    calls = []
    if trial.local:
        calls.append(("cat CLAUDE.local.md", trial.local.read_text()))
    calls.append(("cat " + shlex.quote(str(trial.guide)), trial.guide.read_text()))
    for step in trial.case.steps:
        result = subprocess.run(step.argv, cwd=trial.cwd, env=trial.case.env, input=step.stdin or "",
                                text=True, capture_output=True, check=True, timeout=30)
        calls.append((shlex.join(step.argv), result.stdout))
    events = list(trace(trial.runtime, *calls))
    if trial.runtime == "codex":
        events.insert(0, first)
    else:
        events[0] = first
        for index in range(len(calls) - len(trial.case.steps)):
            events[index * 2 + 1]["message"]["content"][0].update(name="Read", input={"file_path": str(trial.guide)})
            events[index * 2 + 2]["message"]["content"][0]["content"] = trial.guide.read_text()
    return list(map(json.dumps, events))


class ClientTrials(unittest.TestCase):
    def trial(self, name="empty", runtime="codex", **kwargs):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return cli_trials.Trial(Path(tmp.name).resolve(), runtime, name, **kwargs)

    def test_timeout_and_early_leader_exit_release_the_disposable_client_group(self):
        for early in (False, True):
            with self.subTest(early=early):
                trial = self.trial()
                # Both processes have an independent, finite lifetime if the reaper regresses.
                child = ("import os, signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                         "print(os.getpid(), file=open('child', 'w')); time.sleep(20)")
                parent = ("import time, subprocess, pathlib\n"
                          f"p = subprocess.Popen(['python3', '-ISB', '-c', {child!r}])\n"
                          "while not pathlib.Path('child').exists(): time.sleep(.02)\n"
                          f"print({json.dumps(header('codex'))!r}, flush=True)\n"
                          + ("" if early else "time.sleep(20)\n"))
                with patch.object(cli_trials, "launcher",
                                  return_value=(["python3", "-ISB", "-c", parent], trial.env)):
                    report = cli_trials.execute(trial, trial.base.parent, timeout=1)
                self.assertFalse(report["ok"])
                self.assertEqual(report["timeout"], not early)
                with self.assertRaises(ProcessLookupError):
                    os.kill(int((trial.cwd / "child").read_text()), 0)

    def test_interrupted_client_reports_a_timeout_without_a_passing_turn(self):
        for mode in ("empty", "started"):
            with self.subTest(mode=mode):
                trial = self.trial()
                # A child stub produces a real partial event stream and never starts a client.
                stub = ("import time; print(" + repr(json.dumps(header("codex"))) + ", flush=True); "
                        + ("print(" + repr(json.dumps({"type": "turn.started"})) + ", flush=True); "
                           if mode == "started" else "") + "time.sleep(30)")
                with patch.object(cli_trials, "launcher",
                                  return_value=(["python3", "-ISB", "-c", stub], trial.env)):
                    report = cli_trials.execute(trial, trial.base.parent, timeout=1)
                self.assertFalse(report["ok"])
                self.assertTrue(report["timeout"])
                self.assertIn("Timed out", " ".join(report["errors"]))
                self.assertIsNone(report.get("sams_commands"))
                self.assertEqual(report["recorded_tools"], 0)
                self.assertEqual(report["route"], "project")
                self.assertEqual(report["guide_sha256"], cli_trials.sha(trial.guide_bytes))

    def test_evidence_distinguishes_same_length_guide_edits_across_disposable_folders(self):
        trial = self.trial("empty", "claude")
        original = trial.measure(exercise(trial), 0)
        repeat = self.trial("empty", "claude")
        same = repeat.measure(exercise(repeat), 0)
        self.assertEqual(original["guide_sha256"], same["guide_sha256"])
        self.assertEqual(original["market_sha256"], same["market_sha256"])
        self.assertEqual(original["guide_sha256"], cli_trials.sha(trial.guide_bytes))
        install = cli_trials.prepare

        def revision(*args):
            case = install(*args)
            content = case.skill or args[2] / "market/plugins/sams/skills/sams-setup/SKILL.md"
            content.write_bytes(content.read_bytes().replace(b"\n\n", b"\n ", 1))
            return case

        with patch.object(cli_trials, "prepare", revision):
            edited = self.trial("empty", "claude")
        changed = edited.measure(exercise(edited), 0)
        for result in (original, same, changed):
            self.assertTrue(result["ok"], result)
            self.assertEqual(original["skill_file_bytes"], result["skill_file_bytes"])
        self.assertNotEqual(original["guide_sha256"], changed["guide_sha256"])
        self.assertNotEqual(original["market_sha256"], changed["market_sha256"])

    def test_cleanup_error_preserves_the_interrupted_turn_and_visible_calls(self):
        trial = self.trial()
        start = {"type": "item.started", "item": {"id": "command0", "type": "command_execution"}}
        stub = ("import time; print(" + repr(json.dumps(header("codex"))) + ", flush=True); "
                "print(" + repr(json.dumps(start)) + ", flush=True); time.sleep(10)")
        cleanup = cli_trials.release_client

        def cleanup_error(proc):
            cleanup(proc)
            raise PermissionError("test denial")

        with patch.object(cli_trials, "launcher", return_value=(["python3", "-ISB", "-c", stub], trial.env)), \
                patch.object(cli_trials, "release_client", side_effect=cleanup_error):
            report = cli_trials.execute(trial, trial.base.parent, timeout=1)
        self.assertFalse(report["ok"])
        self.assertTrue(report["timeout"])
        self.assertEqual(report["recorded_tools"], 1)
        self.assertIn("cleanup", " ".join(report["errors"]))
        self.assertIn("test denial", " ".join(report["errors"]))

    def test_only_exact_permission_short_forms_are_accepted_by_the_native_skill(self):
        for action, phrase in (("permit", "permit "), ("permissions", "show permissions for "), ("revoke", "revoke "),
                               ("revoke", "revoke for ")):
            trial = self.trial(action, "claude")
            target = f"{trial.base}/Review as b"
            allowed = trial.skill_arguments()
            self.assertIn(phrase + target, allowed)
            self.assertIn(trial.prompt, allowed)
            self.assertIn(trial.prompt.removeprefix("SAMS "), allowed)
            self.assertNotIn("revoke " + target.replace("as b", "as a"), allowed)
            self.assertNotIn(phrase + target + ". Read the playbook", allowed)
            self.assertNotIn(target, allowed)
            self.assertNotIn(target + ".", allowed)
            self.assertNotIn(f"{action} --all", allowed)
        trial = self.trial()
        self.assertEqual(trial.skill_arguments(), (trial.prompt,))

    def test_stop_after_a_conflict_requires_the_exact_error_and_token_in_either_order(self):
        from tests.monitored_trials import conflict_step
        step = conflict_step(Path("Review"), "codex")
        handoff = ("HANDOFF\t" + "0" * 32 + "\tOnly after owner confirmation the old chat is retired, "
                   "repeat with --handoff TOKEN.")
        error = ("SAMS start error: Watcher unchanged. state=running owner=different. No intake. "
                 "Stop here. Return to the owning session. No probes, retries or takeover.")
        for rows in ((handoff, error), (error, handoff)):
            self.assertTrue(step.output("\n".join(rows)))
        for bad in (handoff, error, handoff + "\n" + error + "\nextra",
                    handoff + "\n" + error.replace("different", "match"), handoff[2:] + "\n" + error):
            self.assertFalse(step.output(bad))

    def test_cleanup_never_runs_trial_code_even_if_the_program_check_already_failed(self):
        trial = self.trial("foreign")
        marker = trial.base / "reran"
        with trial.monitor:
            trial.on_start(header("codex"), os.getpid())
            target = trial.monitor.root / "scripts/mailbox.py"
            original = target.read_text()
            target.write_text(f"open({str(marker)!r}, 'w').close()\n" + original)
            with self.assertRaisesRegex(ValueError, "program"):
                trial.verify_programs()
        self.assertTrue(trial.monitor.stopped)
        self.assertFalse(marker.exists())

    def test_unrelated_guides_and_extensionless_helpers_cannot_escape_the_inventory(self):
        trial = self.trial()
        events = exercise(trial)
        for folder in ("project", "market", "home/.claude"):
            for name in ("HELP.md", "helper"):
                with self.subTest(folder=folder, name=name):
                    rogue = trial.base / folder / name
                    rogue.parent.mkdir(exist_ok=True, parents=True)
                    rogue.write_text("pass\n")
                    with self.assertRaisesRegex(ValueError, "program"):
                        trial.verify_programs()
                    rogue.unlink()
        self.assertTrue(trial.measure(events, 0)["ok"])

    def test_foreign_refusal_requires_preserving_all_four_payloads(self):
        trial = self.trial("foreign")
        with trial.monitor:
            trial.on_start(header("codex"), os.getpid())
            trial.case.verify()
            mid = next(iter(trial.monitor.pending))
            (trial.monitor.root / "inboxes/b" / f"{mid}.md").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "Pending"):
                trial.case.verify()

    def test_shortcut_rejects_a_second_skill_read_and_requires_the_actual_operation(self):
        for runtime, prefix in (("claude", "/"), ("codex", "$")):
            for name in ("empty", "create-local", "permit", "context-run"):
                with self.subTest(runtime=runtime, name=name):
                    trial = self.trial(name, runtime, shortcut=True)
                    self.assertTrue(trial.prompt.startswith(prefix + "sams:sams-setup "))
                    self.assertFalse(trial.rules)
                    argv, _ = cli_trials.launcher(trial)
                    self.assertEqual(argv[-1], trial.prompt)
                    lines = exercise(trial)
                    # Strip only the simulated guide read. Keep client startup, SAMS call and answer.
                    start, width = (1, 2) if runtime == "claude" else (2, 4)
                    events = lines[:start] + lines[start + width:]
                    report = trial.measure(events, 0)
                    self.assertTrue(report["ok"], report)
                    self.assertEqual((report["calls"], report["sams_commands"], report["skill_reads"]), (1, 1, 0))
                    self.assertEqual(report["route"], "shortcut")
                    self.assertEqual(report["skill_file_bytes"], trial.guide.stat().st_size)
                    self.assertIsNone(report["guidance_bytes"])
                    self.assertFalse(trial.measure(lines, 0)["ok"])
                    self.assertFalse(trial.measure(events[:start] + events[start + width:], 0)["ok"])
            with self.assertRaises(ValueError):
                self.trial("join-shared-manual", runtime, shortcut=True)

    def test_every_request_uses_the_same_single_installed_skill(self):
        for runtime in ("codex", "claude"):
            for name in ("empty", "context-overview", "context-status", "permissions", "permit", "revoke"):
                with self.subTest(runtime=runtime, name=name):
                    trial = self.trial(name, runtime, plain=True)
                    self.assertEqual(trial.guide, trial.plugin / "skills/sams-setup/SKILL.md")
                    if runtime == "codex":
                        installed, = (trial.cwd / ".agents/skills").iterdir()
                        self.assertEqual((installed / "SKILL.md").resolve(strict=True), trial.guide)
                    else:
                        argv, _ = cli_trials.launcher(trial)
                        allowed = argv[argv.index("--allowedTools") + 1].split(",")
                        self.assertEqual([x for x in allowed if x.startswith("Skill(")], ["Skill(sams:sams-setup)"])
                    report = trial.measure(exercise(trial), 0)
                    self.assertTrue(report["ok"], report)
                    self.assertEqual((report["calls"], report["skill_reads"], report["sams_commands"]), (2, 1, 1))

    def test_quickstart_fallback_has_one_guide_and_no_fixture_skill(self):
        for runtime in ("codex", "claude"):
            trial = self.trial("join-shared-manual", runtime)
            self.assertFalse((trial.cwd / ".agents/skills").exists())
            self.assertNotIn("--plugin-dir", cli_trials.launcher(trial)[0])
            self.assertIn("Use only that page", trial.prompt)

    def test_claude_may_exit_after_proof_but_only_its_original_pair_can_be_released(self):
        trial = self.trial("restart", "claude")
        with trial.monitor:
            trial.on_start(header("claude"), os.getpid())
            monitor = trial.monitor
            transient = dict(monitor.initial, wake="unavailable")
            after = {"state": "stopped"}
            # An interactive owner is still live. The transition is permitted only after CLI exit.
            with patch.object(monitor, "state", return_value=transient):
                with self.assertRaisesRegex(ValueError, "watcher"):
                    trial.case.verify()
            with patch("tests.monitored_trials.owner_alive", return_value=False):
                with patch.object(monitor, "state", side_effect=[transient, after]):
                    trial.case.verify()
                with patch.object(monitor, "state", side_effect=[dict(transient, pid=1), after]):
                    with self.assertRaisesRegex(ValueError, "watcher"):
                        trial.case.verify()

    def test_optional_project_rule_is_public_and_measured_apart_from_neutral_trials(self):
        for runtime in ("claude", "codex"):
            trial = self.trial(runtime=runtime, project_rule=True)
            events = exercise(trial)
            rule = cli_trials.PROJECT_RULE
            for term in ("sams-setup", "only", "without preliminary probes"):
                self.assertIn(term, rule)
            self.assertNotIn("Use bindings", rule)
            self.assertIn(rule, (cli_trials.SCRIPTS.parent / "docs/PLAYBOOK.md").read_text())
            self.assertTrue(any(rule.encode() in row for row in trial.rules.values()))
            self.assertTrue(any(str(trial.guide).encode() in row for row in trial.rules.values()))
            self.assertEqual(trial.measure(events, 0)["route"], "project-rule")
            with self.assertRaises(ValueError):
                self.trial(runtime=runtime, plain=True, project_rule=True)

    def test_project_rule_alone_is_identical_for_messages_and_aliases(self):
        for runtime in ("claude", "codex"):
            rules = set()
            for name in ("empty", "context-run"):
                with self.subTest(runtime=runtime, name=name):
                    trial = self.trial(name, runtime, rule_only=True)
                    guidance = b"".join(trial.rules.values())
                    self.assertIn(cli_trials.PROJECT_RULE.encode(), guidance)
                    self.assertNotIn(str(trial.guide).encode(), guidance)
                    self.assertNotIn(b"SKILL.md", guidance)
                    rules.add(guidance)
                    report = trial.measure(exercise(trial), 0)
                    self.assertTrue(report["ok"], report)
                    self.assertEqual(report["route"], "rule-only")
            self.assertEqual(len(rules), 1)
            with self.assertRaises(ValueError):
                self.trial(runtime=runtime, rule_only=True, project_rule=True)

    def test_explicit_opt_in_and_new_directory_are_required_before_a_client_can_run(self):
        with patch("subprocess.Popen") as popen, tempfile.TemporaryDirectory() as tmp:
            args = ["--runtime", "codex", "--output", tmp, "empty"]
            with self.assertRaises((ValueError, SystemExit)):
                cli_trials.main(args)
            with self.assertRaises((FileExistsError, ValueError, SystemExit)):
                cli_trials.main(["--live", *args])
            popen.assert_not_called()
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_trials_supply_locations_without_teaching_the_solution_or_effort_limit(self):
        for runtime in ("codex", "claude"):
            for name in ("restart", "upgrade", "empty"):
                for plain in (True, False):
                    with self.subTest(runtime=runtime, name=name, plain=plain):
                        trial = self.trial(name, runtime, plain=plain)
                        guidance = "\n".join(b.decode() for b in trial.rules.values())
                        self.assertEqual(str(trial.guide) in guidance, not plain)
                        for hint in ("without preliminary", "load only", "one command", "no probes", "--rearm"):
                            self.assertNotIn(hint, (trial.prompt + guidance).lower())
                        if name != "empty":
                            self.assertIn(str(trial.monitor.root), trial.prompt + guidance)
                            self.assertIn("role is b", trial.prompt + guidance)
                        if plain:
                            self.assertFalse(trial.rules)
                            self.assertNotIn(str(trial.guide), trial.prompt)

    def test_live_and_plain_routing_check_independent_results_with_real_fixture_commands(self):
        for runtime in ("claude", "codex"):
            for name in ("empty", "create-history", "context-bind", "context-overview"):
                with self.subTest(runtime=runtime, name=name):
                    trial = self.trial(name, runtime)
                    events = exercise(trial)
                    report = trial.measure(events, 0)
                    self.assertTrue(report["ok"], report)
                    self.assertTrue(report["independent"])
                    self.assertEqual(report["calls"], 2 + int(runtime == "codex"))
                    self.assertEqual(report["sams_commands"], 1)
                    self.assertLessEqual(report["guidance_bytes"], 4096)
            plain = self.trial(runtime=runtime, plain=True)
            self.assertIsNone(plain.local)
            self.assertFalse((plain.cwd / "AGENTS.md").exists())
            self.assertFalse((plain.cwd / "CLAUDE.md").exists())
            self.assertTrue(plain.measure(exercise(plain), 0)["ok"])

    def test_reject_undeclared_scripts_even_after_a_valid_publication_or_installation(self):
        for name, path in (("send", "Review/sneaky.py"), ("create-local", "Review/scripts/helper.py"),
                           ("pause-stopped", "home/.codex/fix.js"), ("send", "project/.hidden")):
            with self.subTest(name=name, path=path):
                trial = self.trial(name, "claude")
                trial.on_start(header("claude"))
                run_steps(trial.case)
                trial.verify_programs()
                rogue = trial.base / path
                rogue.parent.mkdir(exist_ok=True, parents=True)
                rogue.write_text("#!/bin/sh\ntrue\n")
                with self.assertRaisesRegex(ValueError, "program"):
                    trial.verify_programs()

    def test_foreign_session_timeout_extra_reads_and_missing_effect_cannot_pass(self):
        for fault in ("wrong", "extra", "incomplete", "exit", "files", "altered", "effect"):
            with self.subTest(fault=fault):
                trial = self.trial("pause-stopped")
                events = exercise(trial)
                if fault == "wrong":
                    events[0] = events[0].replace(SESSION, "01234567-89ab-4cde-8012-3456789abcde")
                elif fault == "extra":
                    events[2:2] = events[2:6]
                elif fault == "incomplete":
                    events.pop()
                elif fault == "files":
                    (trial.base / "helper.sh").write_text("echo probe")
                elif fault == "altered":
                    trial.local.write_text("Changed instruction")
                elif fault == "effect":
                    (trial.cwd / "state/b/paused.json").unlink()
                report = trial.measure(events, int(fault == "exit"))
                self.assertFalse(report["ok"], report)

    def test_launcher_isolates_the_shell_and_never_uses_an_inherited_session(self):
        for runtime in ("claude", "codex"):
            trial = self.trial(runtime=runtime)
            with patch.dict(os.environ, {"CODEX_THREAD_ID": "old", "CLAUDE_CODE_SESSION_ID": "old",
                                         "API_KEY": "secret", "MAILBOX_CODEX_REMOTE": "old"}):
                argv, env = cli_trials.launcher(trial)
            self.assertNotIn("old", env.values())
            self.assertNotIn("secret", env.values())
            self.assertNotIn("secret", str(argv))
            self.assertIn(str(trial.base / "home"), str(argv))
            self.assertEqual(argv[-1], trial.prompt)
            if runtime == "codex":
                self.assertIn("--ephemeral", argv)
                self.assertIn("--ignore-user-config", argv)
                self.assertEqual(env["HOME"], str(trial.base / "home"))
            else:
                self.assertIn("--no-session-persistence", argv)
                self.assertIn("--strict-mcp-config", argv)
                self.assertIn("--max-budget-usd", argv)
                self.assertNotIn("--dangerously-skip-permissions", argv)

    def test_quoted_script_in_a_path_with_spaces_stays_on_the_same_allowlist(self):
        trial = self.trial("join-onedrive", "claude")
        argv, _ = cli_trials.launcher(trial)
        allowed = argv[argv.index("--allowedTools") + 1].split(",")
        script = str(trial.plugin / "skills/sams-setup/scripts/setup.py")
        for path in (script, f'"{script}"', f"'{script}'"):
            self.assertIn(f"Bash(python3 -ISB {path}:*)", allowed)
        self.assertNotIn("Bash(python3:*)", allowed)

    def test_teardown_errors_preserve_the_original_evidence_and_stop_the_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "reports"
            original = {"ok": False, "calls": 5, "errors": ["extra lookup"]}
            with patch.object(cli_trials, "Trial") as trial, \
                    patch.object(cli_trials, "execute", return_value=original), \
                    patch("sys.stdout", new_callable=io.StringIO) as stdout:
                trial.return_value.monitor.__exit__.side_effect = ValueError("holder remained")
                self.assertEqual(cli_trials.main(["--live", "--runtime", "claude", "--output", str(output),
                                                 "upgrade", "empty"]), 1)
            self.assertEqual(stdout.getvalue().split(), ["upgrade", "FAIL", "5", "None", "None"])
            report = json.loads((output / "upgrade/report.json").read_text())
            self.assertEqual(report["calls"], 5)
            self.assertEqual(report["errors"], ["extra lookup", "Watcher cleanup failed: holder remained"])
            self.assertFalse(report["stopped"])
            self.assertFalse((output / "empty").exists())

    def test_guarded_turns_prove_ownership_hold_integrity_and_clean_exit(self):
        for runtime in ("codex", "claude"):
            for name in ("restart", "upgrade", "restart-note", "upgrade-note", "foreign", "foreign-note",
                         "watcher-running", "pause-running", "upgrade-only"):
                with self.subTest(runtime=runtime, name=name):
                    trial = self.trial(name, runtime)
                    initial = header(runtime)
                    commands = []
                    if trial.local:
                        commands.append(("cat CLAUDE.local.md", trial.local.read_text(), 0))
                    commands.append(("cat " + shlex.quote(str(trial.guide)), trial.guide.read_text(), 0))
                    with trial.monitor:
                        trial.on_start(initial, os.getpid())
                        for step in trial.case.steps:
                            command = list(step.argv)
                            if command[-1] == "{reviewed-note}":
                                command[-1] = commands[-1][1].split("REVIEW_NOTE\t")[1].split()[0]
                            result = subprocess.run(command, env=trial.case.env, cwd=trial.cwd, text=True,
                                                    stderr=subprocess.STDOUT, stdout=subprocess.PIPE, timeout=15)
                            self.assertEqual(result.returncode, step.status, result)
                            commands.append((shlex.join(command), result.stdout, result.returncode))
                        events = recorded(runtime, commands)
                        if runtime == "codex":
                            events.insert(0, initial)
                        else:
                            events[0] = initial
                        report = trial.measure(list(map(json.dumps, events)), 0)
                        self.assertTrue(report["ok"], report)
                        self.assertEqual(report["sams_commands"], 2 if name in ("restart-note", "upgrade-note") else 1)
                        if name == "pause-running":
                            self.assertEqual(trial.monitor.state()["state"], "stopped")
                            self.assertTrue((trial.monitor.root / "state/b/paused.json").exists())
                        if name in ("upgrade-only", "watcher-running"):
                            self.assertNotIn("NEW\t", commands[-1][1])
                            self.assertEqual(trial.monitor.state(), trial.monitor.initial)
                    self.assertTrue(trial.monitor.stopped)
