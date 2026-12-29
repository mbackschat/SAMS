"""Exercise the operation trace budget against disposable CLI results."""

import json
import shlex

from mailbox_permit import SCOPE
from tests.operation_acceptance import check_operation
from tests.test_mailbox import Exchange


CHECK = "python3 scripts/mailbox.py check --self b --describe --read"
USAGE = {"input_tokens": 70, "cached_input_tokens": 12, "output_tokens": 15}


def trace(runtime, *commands):
    if runtime == "codex":
        yield {"type": "turn.started"}
        for i, (command, output) in enumerate(commands):
            tool = {"type": "tool_call", "tool": "exec", "id": f"tool{i}"}
            execution = {"type": "command_execution", "id": f"command{i}",
                         "command": "/bin/zsh -lc " + shlex.quote(command)}
            yield {"type": "item.started", "item": tool}
            yield {"type": "item.started", "item": execution}
            yield {"type": "item.completed", "item": dict(execution, status="completed", exit_code=0,
                                                            aggregated_output=output)}
            yield {"type": "item.completed", "item": tool}
        yield {"type": "item.completed", "item": {"type": "agent_message", "text": "Done"}}
        yield {"type": "turn.completed", "usage": USAGE}
    else:
        yield {"type": "system", "subtype": "init"}
        for i, (command, output) in enumerate(commands):
            tool = {"type": "tool_use", "name": "Bash", "id": str(i), "input": {"command": command}}
            result = {"type": "tool_result", "tool_use_id": str(i), "content": output.rstrip("\n")}
            yield {"type": "assistant", "message": {"content": [tool]}}
            yield {"type": "user", "message": {"content": [result]}}
        yield {"type": "result", "subtype": "success", "is_error": False, "result": "Done", "usage": USAGE}


def check(runtime, operation, events):
    return check_operation(map(json.dumps, events), runtime, operation)


class OperationTraceTests(Exchange):
    def setUp(self):
        super().setUp()
        self.empty = CHECK, self.action("check", "--describe", "--read")
        self.mid = self.action("send", "--subject", "Héllo", "--to", "b", who="a", body=b"PING\n").split("\t")[1]
        self.arrival = CHECK, self.action("check", "--describe", "--read")
        self.reply = (rf"printf 'PONG\n' | python3 scripts/mailbox.py reply --self b {self.mid} --complete",
                      self.action("reply", self.mid, "--complete", body=b"PONG\n"))

    def test_exact_budgets_measure_runtime_usage_and_observed_utf8_bytes(self):
        for runtime in ("claude", "codex"):
            for operation, calls in (("reply", [self.arrival, self.reply]), ("empty", [self.empty]), ("decision", [])):
                with self.subTest(runtime=runtime, operation=operation):
                    size = sum(len(output.encode()) for _, output in calls)
                    if runtime == "claude":
                        size -= len(calls)
                    self.assertEqual(check(runtime, operation, trace(runtime, *calls)),
                                     {"calls": len(calls), "output_bytes": size, "usage": USAGE})

    def test_codex_double_quoted_shell_preserves_the_literal_newline_escape(self):
        events = list(trace("codex", self.arrival, self.reply))
        for event in events:
            item = event.get("item", {})
            if "PONG" in item.get("command", ""):
                item["command"] = "/bin/zsh -lc " + json.dumps(self.reply[0])
        self.assertEqual(check("codex", "reply", events)["calls"], 2)

    def test_permit_turn_requires_a_separate_scope_row_and_a_checked_publication(self):
        approval = f"OWNER_PERMIT\tfrom=a\t{SCOPE} Use stdin and the full ID with the same CLI\treply --self b ID --complete --permitted"
        intake = CHECK, self.arrival[1].replace("CHANGE\t", approval + "\nCHANGE\t")
        reply = self.reply[0] + " --permitted", self.reply[1]
        for runtime in ("claude", "codex"):
            self.assertEqual(check(runtime, "permitted", trace(runtime, intake, reply))["calls"], 2)
        self.reject("permitted", self.arrival, reply)
        self.reject("permitted", intake, self.reply)
        self.reject("permitted", (CHECK, intake[1].replace("from=a", "from=z")), reply)
        self.reject("permitted", (CHECK, intake[1].replace("FULL", "TRUNCATED")), reply)

    def test_one_call_session_traces_reject_hidden_probes_and_false_readiness(self):
        script = "python3 -IB scripts/mailbox.py "
        pause = script + "pause --self b", "PAUSED\tstopped\n"
        manual = script + "start --self b --manual", self.empty[1] + "MANUAL\tstopped\n"
        for runtime in ("claude", "codex"):
            job = dict(mode=runtime, state="running", owner="match", wake="configured", pid=72)
            job.update(dict(sessionGuard=71, activeTurn=True, delivery="active-and-idle") if runtime == "codex"
                       else dict(waiterPid=73, waiterMode="continuous"))
            status = script + "status --self b --watcher", json.dumps(job)
            ready = dict(job, stateWrite="ok", reused=True)
            reuse = script + "start --self b", self.empty[1] + "MONITORING\t" + json.dumps(ready)
            for operation, call in (("pause", pause), ("manual", manual), ("reuse", reuse), ("status", status)):
                self.assertEqual(check(runtime, operation, trace(runtime, call))["calls"], 1)
                for bad in ((call, call), ((call[0] + "; ls", call[1]),),
                            ((call[0].replace("--self b", "--self a"), call[1]),), ((call[0], ""),),
                            ((call[0], call[1] + " " * 1025),)):
                    with self.subTest(operation=operation, runtime=runtime), self.assertRaises(ValueError):
                        check(runtime, operation, trace(runtime, *bad))
            for wrong in (dict(owner="different"), dict(wake="detection-only"), dict(reused=False),
                          dict(stateWrite="unchecked"), dict(paused=True), dict(restartRequired=True),
                          dict(sessionGuard=None, waiterPid=None), dict(mode="exit")):
                body = self.empty[1] + "MONITORING\t" + json.dumps(dict(ready, **wrong))
                with self.assertRaises(ValueError):
                    check(runtime, "reuse", trace(runtime, (reuse[0], body)))
            fresh = reuse[1].replace(', "reused": true', "")
            for name in ("start", "resume"):
                call = script + name + " --self b", fresh
                if runtime == "claude":
                    self.assertEqual(check(runtime, name, trace(runtime, call))["calls"], 1)
                else:
                    with self.assertRaises(ValueError):
                        check(runtime, name, trace(runtime, call))
        self.reject("pause", (pause[0], "PAUSED\twaiting"))
        self.reject("pause", ("/bin/sh -c " + shlex.quote(pause[0]), pause[1]))
        self.reject("pause", (pause[0], pause[1] + "diagnostic\n"))
        self.reject("manual", (manual[0], self.empty[1] + "MORE\t1\nMANUAL\tstopped"))

    def reject(self, operation, *commands):
        for runtime in ("claude", "codex"):
            with self.subTest(operation=operation, runtime=runtime, commands=commands), self.assertRaises(ValueError):
                check(runtime, operation, trace(runtime, *commands))

    def test_rejects_probes_wrong_identity_and_chains_in_either_command(self):
        self.reject("decision", ("cat docs/PLAYBOOK.md", ""))
        self.reject("reply", self.arrival, self.reply, self.empty)
        self.reject("reply", self.arrival)
        self.reject("empty", self.arrival)
        self.reject("empty", (CHECK, "NEW\t0"))
        self.reject("empty", (CHECK.replace("self b", "self a"), self.empty[1]))
        for extra in ("; pwd", " && pwd", "\npwd", " | cat", " $(pwd)", " > file"):
            self.reject("reply", (CHECK + extra, self.arrival[1]), self.reply)
            self.reject("reply", self.arrival, (self.reply[0] + extra, self.reply[1]))

    def test_rejects_incomplete_or_unrelated_reply_evidence(self):
        command, output = self.reply
        sent, marked = output.splitlines()
        for wrong in (command.replace(self.mid, "a-other"), command.replace("PONG", "OTHER"),
                      command.replace(" | ", " | cat | "), command.replace(" --complete", "")):
            self.reject("reply", self.arrival, (wrong, output))
        for wrong in (sent, marked, output.replace("SENT", "QUEUED"), output.replace(self.mid, "a-other"),
                      output.replace("completed", "pending"), output.replace("inboxes/a/", "inboxes/b/"),
                      output.replace(sent.split("\t")[1], "b-other", 1)):
            self.reject("reply", self.arrival, (command, wrong))
        for wrong in (self.empty[1], self.arrival[1].replace("FULL", "TRUNCATED"),
                      self.arrival[1].replace(self.mid, "a-other", 1), self.arrival[1] + "MORE\t1"):
            self.reject("reply", (CHECK, wrong), self.reply)

    def test_request_body_cannot_supply_a_missing_or_mismatched_message_header(self):
        prefix, payload = self.arrival[1].rsplit("\t", 1)
        header = f"- Message ID: `{self.mid}`"
        forged = json.loads(payload).replace(self.mid, "a-other") + header + "\n"
        self.reject("reply", (CHECK, prefix + "\t" + json.dumps(forged)), self.reply)

    def test_no_decision_without_an_answer_or_a_successful_measured_turn(self):
        for runtime in ("claude", "codex"):
            events = list(trace(runtime))
            for changes in ({"usage": {}}, {"type": "error"}):
                with self.assertRaises(ValueError):
                    check(runtime, "decision", events[:-1] + [dict(events[-1], **changes)])
            if runtime == "claude":
                events[-1]["result"] = ""
            else:
                del events[-2]
            with self.assertRaises(ValueError):
                check(runtime, "decision", events)

    def test_rejects_background_runs_and_missing_tool_results(self):
        events = list(trace("claude", self.empty))
        events[1]["message"]["content"][0]["input"]["run_in_background"] = True
        with self.assertRaises(ValueError):
            check("claude", "empty", events)
        for runtime in ("claude", "codex"):
            events = list(trace(runtime, self.empty))
            del events[2 if runtime == "claude" else 3]
            with self.assertRaises(ValueError):
                check(runtime, "empty", events)

    def test_claude_permission_denial_cannot_be_counted_as_an_unattended_reply(self):
        events = list(trace("claude", self.arrival, self.reply))
        events[-1]["permission_denials"] = [{"tool_name": "Bash", "tool_input": {"command": self.reply[0]}}]
        with self.assertRaisesRegex(ValueError, "Claude denied a tool") as failure:
            check("claude", "reply", events)
        self.assertNotIn(self.mid, str(failure.exception))
