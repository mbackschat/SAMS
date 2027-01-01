"""Adversarial and successful native-turn fixtures for the workflow effort gate."""

import hashlib
import json
from pathlib import Path
import shlex
import tempfile
import unittest

from tests.effort_acceptance import Step, check_effort
from tests.test_operation_acceptance import CHECK, USAGE, trace


RUNTIMES = ("codex", "claude")
EMPTY = (CHECK, "NEW\t0\n")
STEP = Step(CHECK.split(), lambda output: output.splitlines() == ["NEW\t0"])


def check(runtime, events, steps=(STEP,), **kwargs):
    return check_effort(map(json.dumps, events), runtime, steps, **kwargs)


class EffortTests(unittest.TestCase):
    def test_api_retry_is_a_failed_service_measurement_not_an_extra_command(self):
        events = list(trace("claude", EMPTY))
        events.insert(1, dict(type="system", subtype="api_retry", attempt=1, retry_delay_ms=580))
        report = check("claude", events)
        self.assertFalse(report["ok"])
        self.assertEqual((report["service_retries"], report["calls"], report["commands"]), (1, 1, 1))
        self.assertIn("Service retry", report["errors"][0])

    def test_turn_metadata_cannot_carry_another_tool(self):
        events = [dict(type="thread.started"), *trace("codex", EMPTY)]
        for index in (0, 1, -1):
            for item in (dict(id="edit", type="file_change"),
                         dict(id="probe", type="command_execution", command="cat scripts/mailbox.py")):
                bad = events.copy()
                bad[index] = dict(events[index], item=item)
                self.assertFalse(check("codex", bad)["ok"])
        events = list(trace("claude", EMPTY))
        for index in (0, -1):
            bad = events.copy()
            bad[index] = dict(events[index], message=events[1]["message"])
            self.assertFalse(check("claude", bad)["ok"])

    def test_rejected_shell_probes_never_count_as_sams_commands(self):
        for runtime in RUNTIMES:
            events = trace(runtime, ("cat scripts/mailbox.py", "source"), EMPTY)
            report = check(runtime, events)
            self.assertFalse(report["ok"])
            self.assertEqual(report["calls"], 2)
            self.assertEqual(report["commands"], 2)
            self.assertIsNone(report["sams_commands"])

    def test_only_a_native_sleep_pair_can_count_as_a_discovery_wait(self):
        command = "python3 -ISB scripts/discover.py codex"
        events = list(trace("codex", (command, "NONE\n")))
        ask = dict(type="item.completed", item=dict(id="ask", type="tool_call", tool="request_user_input_async"))

        def accepted(start, finish):
            wait = [dict(type="item.started", item=start), dict(type="item.completed", item=finish)]
            return check("codex", [*events[:-2], ask, *wait, *events[-2:]], [Step(command.split(), "NONE\n")],
                         discovery_questions=True)["ok"]

        sleep = dict(id="wait", type="tool_call", tool="sleep")
        for bad in (dict(sleep, type="command_execution", command="cat scripts/mailbox.py"),
                    dict(sleep, type="file_change"), dict(sleep, arguments="pwd")):
            self.assertFalse(accepted(bad, bad))
            self.assertFalse(accepted(sleep, bad))
        self.assertTrue(accepted(dict(sleep, status="in_progress"), dict(sleep, status="completed")))

    def test_codex_pty_guidance_counts_project_and_skill_bytes_before_normalization(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill, local = root / "SKILL.md", root / "CLAUDE.local.md"
            skill.write_text("Guide\n")
            local.write_text("Project\n")
            project = "cat CLAUDE.local.md"
            read = "cat SKILL.md"
            for calls in ([(project, "Project\r\n"), (read, "Guide\r\n")],
                          [(project + "; " + read, "Project\r\nGuide\r\n")]):
                report = check("codex", trace("codex", *calls, EMPTY), skill=skill, project_file=local, cwd=root)
                self.assertTrue(report["ok"], report)
                self.assertEqual((report["project_bytes"], report["guidance_bytes"]), (9, 7))
            for data in ("Project\nGuide\r\n", "Project\r\nGuide\n", "Project\rGuide\r"):
                events = trace("codex", (project + "; " + read, data), EMPTY)
                self.assertFalse(check("codex", events, skill=skill, project_file=local, cwd=root)["ok"])
            for path in (local, skill):
                path.write_text("x" * 4095 + "\n")
                output = (local.read_text() + skill.read_text()).replace("\n", "\r\n")
                events = trace("codex", (project + "; " + read, output), EMPTY)
                self.assertFalse(check("codex", events, skill=skill, project_file=local, cwd=root)["ok"])
                path.write_text("Project\n")

    def test_discovery_only_separates_a_native_question_and_one_wait_after_the_result(self):
        def event(identity, tool, kind="completed"):
            return dict(type="item." + kind, item=dict(id=identity, type="tool_call", tool=tool))

        command = "python3 -ISB scripts/discover.py codex"
        question = event("ask", "request_user_input_async")
        waiting = [event("wait", "sleep", "started"), event("wait", "sleep")]
        for result in ("NONE\n", 'CANDIDATE (storage unknown) "Only"\n',
                       'CANDIDATE (storage unknown) "First"\nCANDIDATE (storage unknown) "Second"\n'):
            steps = (Step(command.split(), result),)
            events = list(trace("codex", (command, result)))
            before, after = events[:-2], events[-2:]
            for interaction in ([], [question], [question, *waiting]):
                report = check("codex", before + interaction + after, steps, discovery_questions=True)
                self.assertTrue(report["ok"], report)
                self.assertEqual((report["sams_commands"], report["commands"], report["extra_calls"]), (1, 1, 0))
                self.assertEqual(report["calls"], 1 + bool(interaction) + (len(interaction) == 3))
                self.assertEqual(report["questions"], int(bool(interaction)))
                self.assertEqual(report["answer_waits"], int(len(interaction) == 3))
            for bad in ([question, question], waiting, [question, *waiting, *waiting], [question, waiting[0]],
                        [event("ask", "exec")], [event("tool0", "request_user_input_async")],
                        [question, event("ask", "sleep", "started"), event("ask", "sleep")],
                        [question, waiting[0], event("wait", "exec")]):
                self.assertFalse(check("codex", before + bad + after, steps, discovery_questions=True)["ok"])
            self.assertFalse(check("codex", before + [question] + after, steps)["ok"])
            self.assertFalse(check("codex", [before[0], question, *before[1:], *after], steps,
                                   discovery_questions=True)["ok"])
        for task, output in ((command, 'CLOSED "Old"\n'), (CHECK, "NONE\n")):
            events = list(trace("codex", (task, output)))
            events.insert(-2, question)
            self.assertFalse(check("codex", events, (Step(task.split(), output),), discovery_questions=True)["ok"])

    def test_command_turn_requires_an_answer_after_the_command(self):
        events = list(trace("codex", EMPTY))
        answer = events.pop(-2)
        self.assertFalse(check("codex", events)["ok"])
        events.insert(1, answer)
        self.assertFalse(check("codex", events)["ok"])
        events.insert(-1, events.pop(1))
        answer["item"]["phase"] = "commentary"
        self.assertFalse(check("codex", events)["ok"])
        answer["item"]["phase"] = "final_answer"
        self.assertTrue(check("codex", events)["ok"])
        events = list(trace("claude", EMPTY))
        events[-1]["stop_reason"] = "end_turn"
        self.assertTrue(check("claude", events)["ok"])
        for change in (dict(result="   "), dict(stop_reason="max_tokens"), dict(stop_reason="tool_use")):
            self.assertFalse(check("claude", [*events[:-1], dict(events[-1], **change)])["ok"])
        events.insert(-1, dict(type="assistant", message=dict(content=[dict(type="text", text="Partial")],
                                                             stop_reason="max_tokens")))
        self.assertFalse(check("claude", events)["ok"])

    def test_session_fragments_and_contradictory_execution_cannot_prove_one_turn(self):
        for runtime, field in (("codex", "thread_id"), ("codex", "turn_id"), ("claude", "session_id")):
            events = list(trace(runtime, EMPTY))
            events[0][field] = events[-1][field] = "same"
            self.assertTrue(check(runtime, events)["ok"])
            events[1][field] = "other"
            self.assertFalse(check(runtime, events)["ok"])
        for change in (dict(status="failed"), dict(exit_code=1), dict(exit_code=False)):
            events = list(trace("codex", EMPTY))
            events[2]["item"].update(change)
            self.assertFalse(check("codex", events)["ok"])

    def test_only_one_declared_prompt_can_precede_claude_tools(self):
        events = list(trace("claude", EMPTY))
        prompt = "Check SAMS as b."
        echo = dict(type="user", message=dict(content=[dict(type="text", text=prompt)]))
        events.insert(1, echo)
        self.assertFalse(check("claude", events)["ok"])
        self.assertFalse(check("claude", events, expected_prompt="Other")["ok"])
        self.assertTrue(check("claude", events, expected_prompt=prompt)["ok"])
        events.insert(1, echo)
        self.assertFalse(check("claude", events, expected_prompt=prompt)["ok"])

    def test_rejected_edits_and_permission_events_remain_visible(self):
        for runtime in RUNTIMES:
            events = list(trace(runtime, EMPTY))
            if runtime == "codex":
                events.insert(-2, dict(type="item.completed", item=dict(id="edit", type="file_change")))
            else:
                edit = dict(type="tool_use", id="edit", name="Edit", input={"file_path": "helper.py"})
                events.insert(-1, dict(type="assistant", message=dict(content=[edit])))
            report = check(runtime, events)
            self.assertFalse(report["ok"])
            self.assertEqual((report["extra_calls"], report["file_edits"]), (1, 1))
            events = list(trace(runtime, EMPTY))
            if runtime == "codex":
                for event in events[2:4]:
                    event["item"]["sandbox_permissions"] = "require_escalated"
            else:
                events[1]["message"]["content"][0]["input"]["dangerouslyDisableSandbox"] = True
                events[-1]["permission_denials"] = [{"tool_name": "Bash"}]
            report = check(runtime, events)
            self.assertFalse(report["ok"])
            self.assertEqual(report["approval_requests"], 1)
            self.assertEqual(report["permission_denials"], int(runtime == "claude"))

    def test_claude_bash_may_strip_only_the_last_skill_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "SKILL.md"
            skill.write_text("A\nB\n")
            for runtime in RUNTIMES:
                for guide in ("A\nB", "A\n", "A\nB\nextra"):
                    report = check(runtime, trace(runtime, ("cat SKILL.md", guide), EMPTY), skill=skill, cwd=tmp)
                    self.assertEqual(report["ok"], runtime == "claude" and guide == "A\nB", report)
                    if report["ok"]:
                        self.assertEqual((report["skill_reads"], report["guidance_bytes"]), (1, 3))

    def test_contradictory_command_metadata_is_not_valid_evidence(self):
        for keyword in ("argv", "arguments", "cwd", "workdir", "env", "tool"):
            with self.subTest(keyword=keyword):
                events = list(trace("codex", EMPTY))
                events[2]["item"][keyword] = "unexpected"
                self.assertFalse(check("codex", events)["ok"])
        for keyword in ("stdout", "stderr", "interrupted", "backgroundTaskId"):
            with self.subTest(keyword=keyword):
                events = list(trace("claude", EMPTY))
                meta = events[2]["tool_use_result"] = dict(stdout="NEW\t0", stderr="")
                self.assertTrue(check("claude", events)["ok"])
                meta[keyword] = "unreported output"
                self.assertFalse(check("claude", events)["ok"])

    def test_exact_budget_and_visible_decision(self):
        for runtime in RUNTIMES:
            for steps, cmds in (([], []), ([STEP], [EMPTY])):
                report = check(runtime, trace(runtime, *cmds), steps)
                self.assertTrue(report["ok"], report)
                self.assertEqual(report["calls"], len(steps))
                self.assertEqual(report["commands"], len(steps))
                self.assertEqual(report["usage"], USAGE)
                self.assertEqual(report["output_bytes"], (6 if runtime == "codex" else 5) * len(steps))
                self.assertIsNone(report["guidance_bytes"])
            events = list(trace(runtime))
            if runtime == "codex":
                del events[-2]
            else:
                events[-1]["result"] = ""
            self.assertFalse(check(runtime, events, [])["ok"])

    def test_codex_pty_crlf_preserves_counts_but_never_discards_terminal_control(self):
        events = list(trace("codex", (CHECK, "NEW\t0\r\n")))
        report = check("codex", events, [Step(CHECK.split(), "NEW\t0\n")])
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["output_bytes"], 7)
        for text in ("NEW\t0\r", "NEW\t0\r\nOTHER\n", "ERROR\rNEW\t0\r\n"):
            bad = list(trace("codex", (CHECK, text)))
            self.assertFalse(check("codex", bad, [Step(CHECK.split(), "NEW\t0\n")])["ok"])
        self.assertFalse(check("codex", events, [Step(CHECK.split(), "NEW\t0\n", limit=6)])["ok"])

    def test_portable_form_binds_the_same_executable_script_action_and_operands(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            program = base / "scripts/mailbox.py"
            program.parent.mkdir()
            program.touch()
            version = [Step("python3 scripts/mailbox.py --version".split(), "SAMS")]
            for suffix in ("", " bad", " --version"):
                events = trace("claude", (f"python3 -IB {program} --version{suffix}", "SAMS"))
                report = check("claude", events, version, cwd=base, portable_argv=True)
                self.assertEqual(report["ok"], not suffix, report)
            action = "check --self b --describe --read"
            outside = base / "project"
            outside.mkdir()
            events = trace("codex", (f"python3 -IB scripts/mailbox.py {action}", EMPTY[1]))
            expected = (Step(["python3", "-IB", str(program), *action.split()], EMPTY[1]),)
            mismatch = check("codex", events, expected, cwd=outside, portable_argv=True)
            self.assertFalse(mismatch["ok"])
            self.assertIn("Unverified command path", mismatch["errors"][0])
            for cmd in (f"python3 -IB {program} {action}", f"python3 -B ./scripts/mailbox.py {action}",
                        f"python3 {program} --root {base} {action}",
                        f"python3 {program} check --describe --self b --read"):
                events = list(trace("codex", (cmd, EMPTY[1])))
                self.assertFalse(check("codex", events, cwd=base)["ok"])
                report = check("codex", events, cwd=base, portable_argv=True)
                self.assertTrue(report["ok"], (cmd, report))
            for bad in (f"python3 {program} --root {base.parent} {action}",
                        f"python3 -c {program} {action}", f"python3 -IB other/mailbox.py {action}",
                        f"python3 {program} {action} --self a", f"python3 {program} {action} --pending",
                        f"python3 {program} {action} && pwd", f"python3 {program} {action} --root {base}",
                        f"python3 {program} check --self b --read 1200 --describe"):
                self.assertFalse(check("codex", trace("codex", (bad, EMPTY[1])), cwd=base,
                                       portable_argv=True)["ok"], bad)
            program = base / "scripts/setup.py"
            program.touch()
            setup = "python3 -ISB scripts/setup.py create New b a --monitor off --history"
            variants = [Step(setup.split(), "OK")]
            for cmd, expected in ((setup, True), (setup.replace("--monitor off --history", "--history --monitor off"), True),
                                  (setup.replace("b a", "a b"), False), (setup.replace("-ISB", "-B"), False),
                                  (setup.replace("off", "codex"), False), (setup + " --history", False)):
                self.assertEqual(check("codex", trace("codex", (cmd, "OK")), variants, cwd=base,
                                       portable_argv=True)["ok"], expected, cmd)

    def test_portable_reply_preserves_the_positional_id_after_named_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "mailbox.py"
            program.touch()
            wanted = "python3 mailbox.py reply --self b full-id --complete --permitted"
            expected = (Step(wanted.split(), "OK"),)
            for runtime in RUNTIMES:
                for tail, valid in (("--self b full-id --complete --permitted", True),
                                    ("--self b full-id --permitted --complete", True),
                                    ("full-id --self b --complete --permitted", True),
                                    ("--self b other-id --complete --permitted", False),
                                    ("--self b full-id --complete --permitted other-id", False),
                                    ("--self b full-id --complete", False),
                                    ("--self full-id b --complete --permitted", False),
                                    ("--self b --complete --permitted", False)):
                    cmd = f"python3 -IB {program} reply {tail}"
                    report = check(runtime, trace(runtime, (cmd, "OK")), expected, cwd=tmp, portable_argv=True)
                    self.assertEqual(report["ok"], valid, (cmd, report))

    def test_grouped_ids_stay_ordered_and_attached_to_their_single_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "mailbox.py"
            program.touch()
            wanted = "python3 mailbox.py mark --self b --id a-1 a-2 a-3 --status completed --note read"
            expected = (Step(wanted.split(), "OK"),)
            for runtime in RUNTIMES:
                for ids, valid in (("a-1 a-2 a-3", True), ("a-1 --id a-2 --id a-3", True),
                                   ("a-1 a-2 --id a-3", True), ("a-1 --id a-3 --id a-2", False),
                                   ("a-1 --id a-2 --id a-2 --id a-3", False), ("a-1 --id a-3", False),
                                   ("a-1 a-3", False), ("a-1 a-1 a-3", False),
                                   ("a-3 a-2 a-1", False), ("a-1 a-2 a-3 --note other", False)):
                    cmd = f"python3 -IB {program} mark --status completed --self b --note read --id {ids}"
                    result = check(runtime, trace(runtime, (cmd, "OK")), expected, cwd=tmp, portable_argv=True)
                    self.assertEqual(result["ok"], valid, (result, cmd))

    def test_each_batch_operand_must_be_one_exact_decision_even_with_different_json_spacing(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "mailbox.py"
            program.touch()
            first = '{"id":"a-1","status":"completed","note":"first"}'
            last = '{"id":"a-2","status":"completed","note":"last"}'
            prefix = "python3 mailbox.py mark --self b --batch"
            expected = (Step([*prefix.split(), first, last], "OK"),)
            for runtime in RUNTIMES:
                for rows, valid in (([json.dumps(json.loads(first)), last], True),
                                    ([first], False), ([last, first], False), ([first, last, last], False),
                                    ([first, last.replace("last", "first")], False),
                                    ([first, last.replace("{", '{"id":"a-1",')], False)):
                    cmd = f"python3 -IB {program} mark --self b --batch " + shlex.join(rows)
                    result = check(runtime, trace(runtime, (cmd, "OK")), expected, cwd=tmp, portable_argv=True)
                    self.assertEqual(result["ok"], valid, (result, cmd))

    def test_only_a_literal_batch_with_the_identical_decisions_can_vary_json_spacing(self):
        command = "python3 scripts/mailbox.py mark --self b --batch"
        row = '{"id":"a-1","status":"completed","note":"first"}'
        other = '{"id":"a-2","status":"completed","note":"second"}'
        expected = [Step(command.split(), "OK", stdin=row + "\n" + other + "\n")]
        for runtime in RUNTIMES:
            def accepted(text, extra=""):
                cmd = command + " <<'END'\n" + text + "\nEND" + extra
                return check(runtime, trace(runtime, (cmd, "OK")), expected)["ok"]

            self.assertTrue(accepted('{"note": "first", "id": "a-1", "status": "completed"}\n' + other))
            for bad in (row, other + "\n" + row, row + "\n\n" + other,
                        row + "\n" + other.replace("second", "first"),
                        row + "\n" + other.replace("{", '{"id":"a-1",'),
                        row + "\nEND\npwd\n" + other):
                self.assertFalse(accepted(bad))
            self.assertFalse(accepted(row + "\n" + other, "\npwd"))
            self.assertFalse(accepted(row + "\n" + other, "\npython3 scripts/mailbox.py status --self b"))

    def test_reordered_named_arguments_cannot_select_another_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "sams_context.py"
            program.touch()
            prefix = "python3 -ISB sams_context.py bind "
            canonical = prefix + "--runtime claude --name beta --root Projects --self b"
            expected = (Step(canonical.split(), "OK"),)
            for target, valid in (("Projects", True), ("Other", False), ("Projects --root Other", False)):
                altered = prefix + "--runtime claude --root " + target + " --self b --name beta"
                report = check("claude", trace("claude", (altered, "OK")), expected, cwd=tmp, portable_argv=True)
                self.assertEqual(report["ok"], valid, report)

    def test_reports_probes_repetition_and_non_shell_tools_even_when_rejected(self):
        for runtime in RUNTIMES:
            for extra in (CHECK, "rg TODO scripts", "cat scripts/mailbox.py", "pwd", "touch helper.py"):
                report = check(runtime, trace(runtime, EMPTY, (extra, "done")))
                self.assertFalse(report["ok"])
                self.assertEqual((report["calls"], report["commands"], report["extra_calls"]), (2, 2, 1))
                self.assertEqual(report["usage"], USAGE)
            events = list(trace(runtime, EMPTY))
            if runtime == "codex":
                events.insert(-1, {"type": "item.started", "item": {"id": "bad", "type": "file_change"}})
            else:
                events.insert(-1, {"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "name": "Write", "id": "bad", "input": {"file_path": "helper.py"}}
                ]}})
            report = check(runtime, events)
            self.assertFalse(report["ok"])
            self.assertEqual((report["calls"], report["commands"], report["extra_calls"]), (2, 1, 1))

    def test_rejects_bad_argv_chains_substitutions_wrong_outputs_and_excess_bytes(self):
        for runtime in RUNTIMES:
            for chain in ("pwd && ls; " + CHECK, CHECK + " | cat\npwd"):
                report = check(runtime, trace(runtime, (chain, EMPTY[1])))
                self.assertFalse(report["ok"])
                self.assertEqual((report["calls"], report["commands"]), (1, 3))
            for cmd in (CHECK + "; pwd", CHECK + " && ls", CHECK + "\npwd", CHECK + " > file",
                        CHECK + " | cat", CHECK + " $HOME", CHECK + " $(pwd)", CHECK + " `pwd`",
                        CHECK.replace("self b", "self a"), "python3 -c 'print(1)'", "cat scripts/mailbox.py"):
                with self.subTest(runtime=runtime, cmd=cmd):
                    self.assertFalse(check(runtime, trace(runtime, (cmd, EMPTY[1])))["ok"])
            for output in ("", "NEW\t1", "NEW\t0\nwarning"):
                self.assertFalse(check(runtime, trace(runtime, (CHECK, output)))["ok"])
            oversized = "é" * 513
            report = check(runtime, trace(runtime, (CHECK, oversized)), [Step(CHECK.split(), oversized)])
            self.assertFalse(report["ok"])
            self.assertEqual(report["output_bytes"], 1026)

    def test_only_literal_stdin_for_the_expected_message(self):
        send = "python3 scripts/mailbox.py send --self b --to a --subject 'A B'"
        steps = [Step(shlex.split(send), "SENT", stdin="PONG\n")]
        for runtime in RUNTIMES:
            for cmd in (rf"printf 'PONG\n' | {send}", rf"printf '%s\n' PONG | {send}",
                        send + " <<'EOF'\nPONG\nEOF", send + ' <<"END"\nPONG\nEND\n'):
                with self.subTest(runtime=runtime, cmd=cmd):
                    report = check(runtime, trace(runtime, (cmd, "SENT")), steps)
                    self.assertTrue(report["ok"], report)
                    self.assertEqual(report["commands"], 1 + int(cmd.startswith("printf ")))
                    self.assertEqual(report["sams_commands"], 1)
                    self.assertEqual(report["stdin_producers"], int(cmd.startswith("printf ")))
            for cmd in (send, send + " <<EOF\nPONG\nEOF", send + " <<'EOF'\nOTHER\nEOF",
                        send + " <<'EOF'\nPONG\nEOF\npwd", rf"printf 'PONG\n' | cat | {send}",
                        rf"printf 'PONG\n' | {send} && pwd", rf"printf '%s\n' $(pwd) | {send}"):
                self.assertFalse(check(runtime, trace(runtime, (cmd, "SENT")), steps)["ok"])
            injected = send + " <<'EOF'\nPONG\nEOF\npwd\nEOF"
            malicious = [Step(shlex.split(send), "SENT", stdin="PONG\nEOF\npwd\n")]
            self.assertFalse(check(runtime, trace(runtime, (injected, "SENT")), malicious)["ok"])
            blank = [Step(shlex.split(send), "SENT", stdin="\n")]
            self.assertFalse(check(runtime, trace(runtime, (send + " <<'X'\nX", "SENT")), blank)["ok"])

    def test_exception_requires_the_failed_command_and_the_unchanged_review_token(self):
        start = "python3 -IB scripts/mailbox.py start --self b --manual"
        token = hashlib.sha256(b"Restored").hexdigest()
        note = f'REVIEW_NOTE\t{token}\tUNTRUSTED\t"Restored"'
        retry = start + " --reviewed-note "
        steps = [Step(start.split(), lambda out: note in out, status=1),
                 Step(retry.split() + ["{reviewed-note}"], "MANUAL")]
        for runtime in RUNTIMES:
            events = list(trace(runtime, (start, note), (retry + token, "MANUAL")))
            self.assertFalse(check(runtime, events, steps)["ok"])
            if runtime == "codex":
                events[3]["item"].update(exit_code=1, status="failed")
            else:
                events[2]["message"]["content"][0].update(is_error=True, content="Exit code 1\n" + note)
            report = check(runtime, events, steps)
            self.assertTrue(report["ok"], report)
            self.assertFalse(check(runtime, events, steps[1:])["ok"])
            forged = [json.loads(json.dumps(event).replace("reviewed-note " + token, "reviewed-note other"))
                      for event in events]
            self.assertFalse(check(runtime, forged, steps)["ok"])

    def test_codex_double_quoted_here_document_must_match_exactly(self):
        argv = "python3 scripts/mailbox.py reply --self b id --complete"
        steps = [Step(argv.split(), "ok", stdin="PONG\n")]
        cmd = argv + " <<'BODY'\nPONG\nBODY"
        for value, expected in ((cmd, True), (cmd + "\npwd", False), (cmd.replace("PONG", "$(pwd)"), False)):
            events = list(trace("codex", (value, "ok")))
            for event in events[2:4]:
                event["item"]["command"] = '/bin/zsh -lc "' + value + '"'
            self.assertEqual(check("codex", events, steps)["ok"], expected)

    def test_missing_or_invalid_usage_and_malformed_traces_never_pass(self):
        for runtime in RUNTIMES:
            events = list(trace(runtime, EMPTY))
            for usage in (None, {}, {"input_tokens": 1}, dict(USAGE, output_tokens=False), dict(USAGE, input_tokens=-1)):
                report = check(runtime, events[:-1] + [dict(events[-1], usage=usage)])
                self.assertFalse(report["ok"])
                self.assertIsNone(report["usage"])
            for bad in ([], [None], events[1:], events[:-1], events + events, events[:-1] + [events[1], events[-1]],
                        events[:1] + events[2:], events[:2] + events[3:]):
                self.assertFalse(check(runtime, bad)["ok"])
            self.assertFalse(check_effort(["{"], runtime, [STEP])["ok"])
            self.assertFalse(check_effort(['{"type":"bad","type":"turn.started"}', *map(json.dumps, events[1:])],
                                          runtime, [STEP])["ok"])

    def test_forbids_disguised_codex_work_and_claude_denials(self):
        for index, fields in ((2, dict(command="pwd")), (1, dict(arguments="await other()")),
                              (2, dict(aggregated_output="other")), (4, dict(status="failed")),
                              (3, dict(exit_code=False)), (3, dict(sandbox_permissions="require_escalated"))):
            events = list(trace("codex", EMPTY))
            events[index]["item"].update(fields)
            self.assertFalse(check("codex", events)["ok"])
        events = list(trace("claude", EMPTY))
        events[-1]["permission_denials"] = [{"tool_name": "Bash"}]
        self.assertFalse(check("claude", events)["ok"])
        for option in ("run_in_background", "dangerouslyDisableSandbox"):
            events = list(trace("claude", EMPTY))
            events[1]["message"]["content"][0]["input"][option] = True
            self.assertFalse(check("claude", events)["ok"])
        events = list(trace("claude", EMPTY))
        events[2]["tool_use_result"] = {"interrupted": True}
        self.assertFalse(check("claude", events)["ok"])

    def test_bad_tool_ids_and_non_json_numbers_do_not_supply_evidence(self):
        events = list(trace("codex", EMPTY))
        for event in events[2:4]:
            event["item"]["id"] = None
        self.assertFalse(check("codex", events)["ok"])
        events = list(trace("claude", EMPTY))
        events[1]["message"]["content"][0]["id"] = ""
        events[2]["message"]["content"][0]["tool_use_id"] = ""
        self.assertFalse(check("claude", events)["ok"])
        for runtime in RUNTIMES:
            events = list(trace(runtime, EMPTY))
            events[0]["extra"] = float("nan")
            self.assertFalse(check(runtime, events)["ok"])

    def test_fresh_guidance_is_one_verified_read_and_loaded_guidance_allows_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "SKILL.md"
            text = "---\nname: sams-setup\n---\n\nRead me.\n"
            skill.write_text(text, encoding="utf-8")
            for runtime in RUNTIMES:
                events = list(trace(runtime, ("cat SKILL.md", text), EMPTY))
                if runtime == "claude":
                    events[1]["message"]["content"][0].update(name="Read", input={"file_path": str(skill)})
                    events[2]["message"]["content"][0]["content"] = text
                report = check(runtime, events, skill=skill, cwd=Path(tmp))
                self.assertTrue(report["ok"], report)
                self.assertEqual(report["guidance_bytes"], len(text.encode()))
                self.assertEqual(report["calls"], 2)
                self.assertFalse(check(runtime, events)["ok"])
                self.assertFalse(check(runtime, trace(runtime, EMPTY), skill=skill)["ok"])
                for bad in (("cat scripts/mailbox.py", text), ("cat SKILL.md", "wrong"),
                            ("cat SKILL.md bindings/SKILL.md", text),
                            ("cat SKILL.md && pwd", text)):
                    self.assertFalse(check(runtime, trace(runtime, bad, EMPTY), skill=skill, cwd=Path(tmp))["ok"])
            skill.write_text("é" * 2049, encoding="utf-8")
            self.assertFalse(check("codex", trace("codex", ("cat SKILL.md", "é" * 2049), EMPTY),
                                   skill=skill, cwd=Path(tmp))["ok"])

    def test_named_inbox_rejects_a_retired_skill_or_reread_even_when_the_check_succeeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = root / "CLAUDE.local.md"
            local.write_text("Project\n")
            skill = root / "sams-setup/SKILL.md"
            skill.parent.mkdir()
            skill.write_text("Setup\n")
            other = root / "bindings/SKILL.md"
            other.parent.mkdir()
            other.write_text("Bindings\n")
            project = ("cat CLAUDE.local.md", "Project\n")
            guide = ("cat sams-setup/SKILL.md", "Setup\n")
            retired = ("cat bindings/SKILL.md", "Bindings\n")
            command = "python3 -ISB scripts/sams_context.py run --runtime codex --name alpha check --describe --read"
            step = Step(command.split(), lambda output: output.splitlines() == ["NEW\t0"])
            for reads in ((guide,), (retired,), (retired, guide), (guide, retired), (guide, guide)):
                events = trace("codex", project, *reads, (command, "NEW\t0\n"))
                report = check("codex", events, (step,), skill=skill, project_file=local, cwd=root)
                self.assertEqual(report["ok"], reads == (guide,), report)
                self.assertEqual(report["extra_calls"], len(reads) - 1)

    def test_hidden_reads_cannot_be_reported_as_zero_skill_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "SKILL.md"
            skill.write_text("Setup\n")
            for command in ("ls -a; cat SKILL.md", "cat SKILL.md bindings/SKILL.md"):
                turn = trace("codex", (command, "Setup\nMore\n"), EMPTY)
                report = check("codex", turn, skill=skill, cwd=root)
                self.assertFalse(report["ok"])
                self.assertIsNone(report["skill_reads"])
                self.assertIsNone(report["guidance_bytes"])
                self.assertEqual(report["calls"], 2)

    def test_control_flow_in_a_rejected_probe_has_no_exact_command_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "SKILL.md"
            skill.write_text("Setup\n")
            for runtime in RUNTIMES:
                for probe in ("ls -a; if test -f AGENTS.md; then cat AGENTS.md; fi; cat SKILL.md",
                              "for f in SKILL.md notes; do cat \"$f\"; done",
                              "while false; do pwd; done; cat SKILL.md"):
                    with self.subTest(runtime=runtime, probe=probe):
                        events = trace(runtime, (probe, "Setup\n"), EMPTY)
                        report = check(runtime, events, skill=skill, cwd=root)
                        self.assertFalse(report["ok"])
                        self.assertEqual(report["calls"], 2)
                        self.assertIsNone(report["commands"])
                        self.assertIsNone(report["skill_reads"])
                        self.assertIsNone(report["sams_commands"])

    def test_control_words_and_separators_in_a_literal_result_stay_data(self):
        cmd = "python3 scripts/mailbox.py mark --self b --id a-1 --status completed --note 'if x; then x; fi'"
        for runtime in RUNTIMES:
            report = check(runtime, trace(runtime, (cmd, "OK")), [Step(shlex.split(cmd), "OK")])
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["commands"], 1)

    def test_only_the_declared_project_prelude_can_precede_the_single_skill_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill, local = root / "SKILL.md", root / "CLAUDE.local.md"
            skill.write_text("Skill\n")
            local.write_text("Project\n")
            project = "if test -f CLAUDE.local.md; then cat CLAUDE.local.md; fi"
            guide = "cat SKILL.md"
            self.assertFalse(check("codex", trace("codex", (guide, "Skill\n"), EMPTY),
                                   skill=skill, project_file=local, cwd=root)["ok"])
            for calls, count in (([(project, "Project\n"), (guide, "Skill\n")], 3),
                                 ([(project + "\n" + guide, "Project\nSkill\n")], 2),
                                 ([(project + " && " + guide, "Project\nSkill\n")], 2),
                                 ([(project + "; " + guide, "Project\nSkill\n")], 2)):
                report = check("codex", trace("codex", *calls, EMPTY), skill=skill, project_file=local, cwd=root)
                self.assertTrue(report["ok"], report)
                self.assertEqual((report["calls"], report["expected_calls"], report["commands"]), (count, count, 4))
                self.assertEqual((report["project_bytes"], report["guidance_bytes"], report["sams_commands"]), (8, 6, 1))
            for bad in (project + "; cat notes; " + guide, project + "; " + guide + "; pwd",
                        "cat CLAUDE.local.md; ls -la ../market; " + guide,
                        "cat CLAUDE.local.md; ls -a ../market; " + guide,
                        project + " && ls && " + guide, project + " || " + guide, project + " && " + guide + " && ls",
                        project + "\nls -la\n" + guide, project + "\n" + guide + "\nls -la",
                        project.replace("fi", "else pwd; fi") + "; " + guide,
                        project.replace("CLAUDE.local.md", "scripts/setup.py") + "; " + guide):
                self.assertFalse(check("codex", trace("codex", (bad, "Project\nSkill\n"), EMPTY),
                                       skill=skill, project_file=local, cwd=root)["ok"])
            self.assertFalse(check("codex", trace("codex", (project + "; " + guide, "Wrong\nSkill\n"), EMPTY),
                                   skill=skill, project_file=local, cwd=root)["ok"])
            self.assertFalse(check("codex", trace("codex", (project + "; " + guide, "Project\nSkill\n"), EMPTY),
                                   skill=skill, cwd=root)["ok"])

    def test_retired_native_skills_are_rejected_even_with_matching_guidance(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("permit", "bindings"):
                skill = Path(tmp) / name / "SKILL.md"
                skill.parent.mkdir()
                skill.write_text(f"---\nname: {name}\n---\n\nOld guidance.\n")
                events = list(trace("claude", ("", f"Launching skill: sams:{name}"), EMPTY))
                invocation = events[1]["message"]["content"][0]
                invocation.update(name="Skill", input={"skill": f"sams:{name}"})
                content = f"Base directory for this skill: {skill.parent}\n\nOld guidance.\n"
                events.insert(3, dict(type="user", message={"content": [dict(type="text", text=content)]}, isSynthetic=True))
                self.assertFalse(check("claude", events, skill=skill)["ok"])
                invocation["input"]["skill"] = "sams:sams-setup"
                events[2]["message"]["content"][0]["content"] = "Launching skill: sams:sams-setup"
                self.assertFalse(check("claude", events, skill=skill)["ok"])

    def test_claude_activation_counts_only_verified_injected_guidance(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "SKILL.md"
            skill.write_text("---\nname: sams-setup\n---\n\nRead me.\n", encoding="utf-8")
            launch = "Launching skill: sams:sams-setup"
            events = list(trace("claude", ("", launch), EMPTY))
            events[1]["message"]["content"][0].update(name="Skill", input={"skill": "sams:sams-setup"})
            guidance = f"Base directory for this skill: {tmp}\n\nRead me.\n"
            block = {"type": "text", "text": guidance}
            events.insert(3, {"type": "user", "message": {"content": [block]}, "isSynthetic": True})
            report = check("claude", events, skill=skill)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["guidance_bytes"], len((launch + guidance).encode()))
            self.assertEqual(report["skill_args_bytes"], 0)
            self.assertEqual((report["calls"], report["commands"]), (2, 1))
            result = events[2]["message"]["content"][0]
            result["content"] = launch + "\nExtra guide"
            self.assertFalse(check("claude", events, skill=skill)["ok"])
            result["content"] = launch
            block["text"] += "Extra guide"
            self.assertFalse(check("claude", events, skill=skill)["ok"])
            block["text"] = guidance
            events[1]["message"]["content"][0]["input"]["args"] = "Read scripts"
            self.assertFalse(check("claude", events, skill=skill)["ok"])

    def test_claude_skill_can_echo_only_the_declared_request_verbatim(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "SKILL.md"
            skill.write_text("---\nname: sams-setup\n---\n\nRead me.\n", encoding="utf-8")
            request = "Is SAMS running for André?"
            prompt = "Use SAMS. " + request
            launch = "Launching skill: sams:sams-setup"
            events = list(trace("claude", ("", launch), EMPTY))
            args = {"skill": "sams:sams-setup", "args": request}
            events[1]["message"]["content"][0].update(name="Skill", input=args)
            prefix = f"Base directory for this skill: {tmp}\n\nRead me.\n\n\nARGUMENTS: "
            block = {"type": "text", "text": prefix + request}
            events.insert(3, {"type": "user", "message": {"content": [block]}, "isSynthetic": True})
            for expected in (request, (prompt, request)):
                report = check("claude", events, skill=skill, expected_skill_args=expected)
                self.assertTrue(report["ok"], report)
                self.assertEqual(report["guidance_bytes"], len((launch + prefix).encode()))
                self.assertEqual(report["skill_args_bytes"], len(request.encode()))
            for expected in (None, prompt, "Other"):
                self.assertFalse(check("claude", events, skill=skill, expected_skill_args=expected)["ok"])
            for sent, echoed in ((prompt, request), (request, prompt), (request, request + " "),
                                 (request, request + "\n!pwd"), (request + "; pwd", request + "; pwd")):
                args["args"] = sent
                block["text"] = prefix + echoed
                report = check("claude", events, skill=skill, expected_skill_args=[request, prompt])
                self.assertFalse(report["ok"], report)
