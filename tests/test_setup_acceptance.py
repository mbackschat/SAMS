"""Verify that setup trace budgets count calls rather than transport events."""

import json
from pathlib import Path
import shlex
import tempfile
import unittest

from tests.setup_acceptance import check_setup


class SetupTraceTests(unittest.TestCase):
    def setUp(self):
        project = tempfile.TemporaryDirectory()
        self.addCleanup(project.cleanup)
        self.cwd = Path(project.name).resolve()
        self.skill = self.cwd / "skill with spaces" / "SKILL.md"
        self.skill.parent.mkdir()
        self.guide = "---\nname: sams-setup\n---\n\nRun the setup helper.\n"
        self.skill.write_text(self.guide, encoding="utf-8")
        entry = self.skill.parent.relative_to(self.cwd) / "scripts" / "setup.py"
        self.command = f"python3 -ISB {shlex.quote(str(entry))} create 'test dir' blue green --monitor off"
        self.ready = "FOLDER_ONLY\tblue\n"
        self.usage = {"input_tokens": 120, "output_tokens": 24}

    def check(self, runtime, events, operation="create"):
        return check_setup((json.dumps(event) for event in events), runtime, operation, self.skill, self.cwd)

    def codex(self, *commands, wrapped=True):
        yield {"type": "thread.started", "thread_id": "test"}
        yield {"type": "turn.started"}
        for number, (command, output) in enumerate(commands):
            tool = {"type": "tool_call", "tool": "exec", "id": f"tool{number}"}
            execution = {"type": "command_execution", "id": f"command{number}",
                         "command": "/bin/zsh -lc " + shlex.quote(command)}
            if wrapped:
                yield {"type": "item.started", "item": tool}
            yield {"type": "item.started", "item": dict(execution, status="in_progress")}
            yield {"type": "item.completed",
                   "item": dict(execution, status="completed", aggregated_output=output, exit_code=0)}
            if wrapped:
                yield {"type": "item.completed", "item": tool}
        yield {"type": "turn.completed", "usage": self.usage}

    def claude(self, *tools):
        def message(kind, blocks, **fields):
            return dict(type=kind, message={"content": blocks}, **fields)

        yield {"type": "system", "subtype": "init"}
        for number, (name, args, output) in enumerate(tools):
            identifier = f"tool{number}"
            yield message("assistant", [{"type": "tool_use", "name": name, "input": args, "id": identifier}])
            yield message("user", [{"type": "tool_result", "tool_use_id": identifier, "content": output}])
            if name == "Skill":
                guidance = f"Base directory for this skill: {self.skill.parent}\n\nRun the setup helper.\n"
                yield message("user", [{"type": "text", "text": guidance}], isSynthetic=True)
        yield {"type": "result", "subtype": "success", "is_error": False, "usage": self.usage}

    def test_counts_codex_exec_wrapper_and_command_once(self):
        read = "cat " + shlex.quote(str(self.skill))
        for wrapped in (True, False):
            with self.subTest(wrapped=wrapped):
                result = self.check("codex", self.codex((read, self.guide), (self.command, self.ready),
                                                       wrapped=wrapped))
                self.assertEqual(result["calls"], 2)
                self.assertEqual(result["guidance_bytes"], len(self.guide))
                self.assertEqual(result["setup_bytes"], len(self.ready))
                self.assertEqual(result["usage"], self.usage)

    def test_codex_setup_requires_consistent_native_events(self):
        events = list(self.codex((self.command, self.ready)))
        update = dict(type="item.updated", item=dict(events[3]["item"], aggregated_output="FOLDER"))
        events.insert(4, update)
        self.assertEqual(self.check("codex", events)["calls"], 1)
        for index, fields in ((0, dict(type="file_change", id="edit")), (1, dict(type="file_change", id="edit")),
                              (-1, dict(type="file_change", id="edit")), (2, dict(arguments="pwd")),
                              (3, dict(command="rg setup.py scripts")), (4, dict(aggregated_output="other")),
                              (4, dict(exit_code=0)), (4, dict(status="completed")),
                              (5, dict(sandbox_permissions="require_escalated")), (6, dict(status="failed"))):
            bad = events.copy()
            bad[index] = dict(events[index], item=dict(events[index].get("item", {}), **fields))
            with self.subTest(index=index, fields=fields), self.assertRaises(ValueError):
                self.check("codex", bad)

    def test_codex_messages_cannot_disguise_a_command_update(self):
        events = list(self.codex((self.command, self.ready)))
        for item in (dict(type="reasoning", id="command0", text="changed type"),
                     dict(type="agent_message", id="comment", command="cat scripts/setup.py")):
            with self.subTest(item=item), self.assertRaises(ValueError):
                self.check("codex", [*events[:4], dict(type="item.updated", item=item), *events[4:]])
        note = dict(type="item.completed", item=dict(type="agent_message", id="comment", text="Calling setup"))
        self.assertEqual(self.check("codex", [*events[:4], note, *events[4:]])["calls"], 1)

    def test_codex_setup_charges_terminal_bytes_for_skill_and_command(self):
        read = "cat " + shlex.quote(str(self.skill))
        guide = self.guide.replace("\n", "\r\n")
        output = self.ready.replace("\n", "\r\n")
        result = self.check("codex", self.codex((read, guide), (self.command, output)))
        self.assertEqual((result["guidance_bytes"], result["setup_bytes"]), (len(guide), len(output)))
        with self.assertRaises(ValueError):
            self.check("codex", self.codex((read, guide.replace("\r\n", "\n", 1)), (self.command, output)))

    def test_claude_setup_rejects_extra_loaded_guidance_and_interrupted_commands(self):
        launch = ("Skill", {"skill": "sams:sams-setup"}, "Launching skill: sams:sams-setup")
        setup = ("Bash", {"command": self.command}, self.ready)
        for index, key in ((2, "content"), (3, "text")):
            events = list(self.claude(launch, setup))
            events[index]["message"]["content"][0][key] += "\nExtra documentation."
            with self.assertRaises(ValueError):
                self.check("claude", events)
        for result in (dict(interrupted=True), dict(backgroundTaskId="task")):
            events = list(self.claude(setup))
            events[2]["tool_use_result"] = result
            with self.assertRaises(ValueError):
                self.check("claude", events)

    def test_setup_rejects_conflicting_identities_and_invalid_token_counts(self):
        for runtime, events in (("codex", list(self.codex((self.command, self.ready)))),
                                ("claude", list(self.claude(("Bash", {"command": self.command}, self.ready))))):
            for usage in (dict(self.usage, input_tokens=-1), dict(self.usage, cached_input_tokens=False)):
                with self.assertRaises(ValueError):
                    self.check(runtime, events[:-1] + [dict(events[-1], usage=usage)])
            events[0]["session_id"] = "original"
            events[-1]["session_id"] = "other"
            with self.assertRaises(ValueError):
                self.check(runtime, events)

    def test_skill_activation_counts_as_one_call_and_measures_injected_text(self):
        launch = ("Skill", {"skill": "sams:sams-setup"}, "Launching skill: sams:sams-setup")
        command = self.command.replace(" create ", " join ") + " --owncloud /tmp/sync --exchange token --ref ref"
        setup = ("Bash", {"command": command}, self.ready)
        result = self.check("claude", self.claude(launch, setup), operation="join")
        self.assertEqual(result["calls"], 2)
        self.assertGreater(result["guidance_bytes"], len(launch[2]))
        self.assertEqual(result["setup_bytes"], len(self.ready))

    def test_claude_numbered_read_requires_exact_lines_and_allows_displayed_final_newline(self):
        def read(text):
            return self.check("claude", self.claude(("Read", {"file_path": str(self.skill)}, text),
                                                    ("Bash", {"command": self.command}, self.ready)))

        numbered = "\n".join(f"{i}\t{line}" for i, line in enumerate(self.guide.split("\n"), 1))
        compact = numbered.rsplit("\n", 1)[0]
        for output in (numbered, compact, self.guide):
            with self.subTest(output=output):
                self.assertEqual(read(output)["guidance_bytes"], len(output.encode()))
        for output in (compact + "\nextra", compact.replace("3\t", "2\t"), numbered + "\n7\t",
                       compact.replace("Run", "Skip"), compact.split("\n", 1)[1]):
            with self.subTest(output=output), self.assertRaises(ValueError):
                read(output)

    def test_accepts_preloaded_guidance_with_no_observed_read(self):
        result = self.check("codex", self.codex((self.command, self.ready)))
        self.assertEqual(result["calls"], 1)
        self.assertIsNone(result["guidance_bytes"])

    def test_denials_and_client_warnings_invalidate_otherwise_successful_traces(self):
        events = list(self.claude(("Bash", {"command": self.command}, self.ready)))
        events[-1]["permission_denials"] = [{"tool_name": "Bash"}]
        with self.assertRaisesRegex(ValueError, "Claude denied a tool"):
            self.check("claude", events)
        events = list(self.codex((self.command, self.ready)))
        events.insert(1, {"type": "item.completed", "item": {"type": "error", "severity": "warning"}})
        with self.assertRaisesRegex(ValueError, "Codex reported a diagnostic"):
            self.check("codex", events)

    def test_paused_upgrade_allows_one_call_and_no_reverification_or_state_inspection(self):
        command = self.command.split(" create ")[0] + " upgrade 'test dir' blue"
        result = "UPGRADED\t1.2.3\t" + "a" * 40 + "\nBACKUP\t/test/old\nVERIFIED\tsoftware and backup"
        for runtime in ("codex", "claude"):
            def trace(*commands):
                if runtime == "codex":
                    return self.codex(*commands)
                return self.claude(*[("Bash", {"command": cmd}, out) for cmd, out in commands])

            first = (command, result)
            self.assertEqual(self.check(runtime, trace(first), "upgrade")["calls"], 1)
            for calls in ((first, first), (first, ("cat state/blue.md", "")),
                          ((command, "CURRENT\t1.2.3"),), ((command + "; ls", result),),
                          ((command, result.split("VERIFIED")[0]),)):
                with self.subTest(runtime=runtime, calls=calls), self.assertRaises(ValueError):
                    self.check(runtime, trace(*calls), "upgrade")

    def test_opt_out_trace_cannot_pass_as_monitored_setup(self):
        for command, output in ((self.command, "READY\tblue\n"),
                                (self.command.replace(" --monitor off", ""), self.ready)):
            with self.assertRaises(ValueError):
                self.check("codex", self.codex((command, output)))

    def test_rejects_probes_chained_in_one_shell_command(self):
        for extra in ("; pwd", " && pwd", "\npwd", " | cat", ' "$(pwd)"', " > foo",
                      " `pwd`", " $(pwd)", " *"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.check("codex", self.codex((self.command + extra, self.ready)))

    def test_local_setup_cannot_request_software_download_or_chain_a_listing_with_the_skill(self):
        with self.assertRaises(ValueError):
            self.check("codex", self.codex((self.command + " --download", self.ready)))
        with self.assertRaises(ValueError):
            command = "cat " + shlex.quote(str(self.skill)) + "; ls -ld review"
            self.check("codex", self.codex((command, self.guide), (self.command, self.ready)))

    def test_rejects_repeated_setup_and_any_extra_tool_call(self):
        with self.assertRaises(ValueError):
            self.check("codex", self.codex((self.command, self.ready), (self.command, self.ready)))
        for item in ({"type": "tool_call", "tool": "write_stdin"}, {"type": "web_search"},
                     {"type": "mcp_tool_call"}):
            with self.subTest(item=item), self.assertRaises(ValueError):
                events = list(self.codex((self.command, self.ready)))
                events.insert(-1, {"type": "item.started", "item": dict(item, id="extra")})
                self.check("codex", events)
        with self.assertRaises(ValueError):
            self.check("claude", self.claude(("Bash", {"command": self.command}, self.ready),
                                           ("Glob", {"pattern": "*"}, "extra")))

    def test_rejects_background_claude_setup(self):
        with self.assertRaises(ValueError):
            self.check("claude", self.claude(("Bash", {"command": self.command, "run_in_background": True},
                                             self.ready)))

    def test_rejects_missing_result_wrong_helper_and_wrong_operation(self):
        for command in (self.command.replace("setup.py", "other.py"), self.command.replace(" create ", " join ")):
            with self.subTest(command=command), self.assertRaises(ValueError):
                self.check("codex", self.codex((command, self.ready)))
        with self.assertRaises(ValueError):
            self.check("codex", list(self.codex((self.command, self.ready)))[:-1])
        for output in ("", "WAITING\n", "NOT READY\tblue\n", "Warning\n" + self.ready):
            with self.subTest(output=output), self.assertRaises(ValueError):
                self.check("codex", self.codex((self.command, output)))

    def test_checks_utf8_byte_budgets_for_skill_and_setup_output(self):
        with self.assertRaisesRegex(ValueError, "Setup output"):
            self.check("codex", self.codex((self.command, self.ready + "é" * 512)))
        self.skill.write_text("é" * 2049, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Skill"):
            self.check("codex", self.codex((self.command, self.ready)))

    def test_rejects_unpaired_wrappers_and_missing_claude_tool_results(self):
        events = list(self.codex((self.command, self.ready)))
        with self.assertRaises(ValueError):
            self.check("codex", events[:3] + events[-2:])
        events = list(self.claude(("Bash", {"command": self.command}, self.ready)))
        with self.assertRaises(ValueError):
            self.check("claude", events[:2] + events[-1:])

    def test_requires_full_guidance_from_the_selected_skill(self):
        wrong = "cat /tmp/other-skill/SKILL.md"
        selected = "cat " + shlex.quote(str(self.skill))
        for read, output in ((wrong, self.guide), (selected, self.guide[:20]),
                             (selected + "; pwd; ls -la", self.guide)):
            with self.subTest(read=read, output=output), self.assertRaises(ValueError):
                self.check("codex", self.codex((read, output), (self.command, self.ready)))
        numbered = "\n".join(f"{line:6d}\t{text}" for line, text in enumerate(self.guide.splitlines(), 1))
        read = ("Read", {"file_path": str(self.skill)}, numbered)
        setup = ("Bash", {"command": self.command}, self.ready)
        self.assertEqual(self.check("claude", self.claude(read, setup))["calls"], 2)


if __name__ == "__main__":
    unittest.main()
