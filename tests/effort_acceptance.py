"""Measure one complete CLI turn against an independently declared SAMS workflow."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shlex
from typing import Callable, Optional, Sequence, Union

from tests.acceptance import require, sha
from tests.setup_acceptance import (LITERAL_COMMAND, check_guidance, claude_calls, codex_calls, codex_text,
                                    codex_wrapper, read_trace, unique_object)


@dataclass(frozen=True)
class Step:
    """Expect a literal argv, exact output or predicate on visible text, and optional literal stdin."""

    argv: Sequence[str]
    output: Union[str, Callable[[str], bool]]
    limit: int = 1024
    stdin: Optional[str] = None
    status: int = 0


def shell(call):
    name, args, _ = call
    if name == "Bash":
        require(not args.get("run_in_background") and not args.get("dangerouslyDisableSandbox"),
                "Expected foreground Bash without escalation")
        return args["command"]
    require(name == "shell", "Expected a shell command")
    # Codex renders the native shell wrapper with quoted argv. Do not unwrap agent-supplied nested shells.
    wrapper = re.fullmatch(r"/bin/(?:zsh|bash|sh) -l?c (.+)", args, re.DOTALL)
    if not wrapper:
        return args
    quoted = wrapper[1]
    words = shlex.split(quoted)
    require(len(words) == 1 and (quoted == shlex.quote(words[0]) or LITERAL_COMMAND.fullmatch(quoted)
                                or ("$" not in quoted and "`" not in quoted and
                                    quoted in (json.dumps(words[0]), '"' + words[0].replace("\\", "\\\\")
                                               .replace('"', '\\"') + '"'))),
            "Nonliteral Codex wrapper")
    return words[0]


def literal(cmd):
    require(LITERAL_COMMAND.fullmatch(cmd), "Hidden work or nonliteral command")
    return shlex.split(cmd)


def count_chain(cmd, report):
    """Count literal commands in a rejected chain without guessing at branch or loop execution."""
    if LITERAL_COMMAND.fullmatch(cmd):
        return
    controls = {"if", "then", "elif", "else", "fi", "case", "esac", "for", "select", "while", "until",
                "do", "done", "foreach", "end", "repeat", "function"}
    parts = re.split(r"[;&|\n]+", cmd)
    for part in parts:
        part = part.strip(" \t")
        if not LITERAL_COMMAND.fullmatch(part) or part.split(maxsplit=1)[0] in controls:
            report["commands"] = None
            raise ValueError("Hidden work or nonliteral command")
    report["commands"] += len(parts) - 1


def without_stdin(cmd, message, report, *, batch=False):
    if message is None:
        return cmd
    # Match the entire quoted here-document, including the first closing delimiter.
    head, _, body = cmd.partition("\n")
    here = re.fullmatch(r"""(.+?)\s*<<\s*(['"])([A-Za-z_]\w*)\2""", head)
    if here:
        marker = here[3]
        payload, separator, end = body.removesuffix("\n").rpartition("\n")
        require(separator and end == marker and marker not in payload.split("\n") and message.endswith("\n"),
                "Unexpected here-document")
        if batch:
            # Only mark decisions are compared as data. Message bodies must still be byte-exact.
            def rows(text):
                return [json.loads(row, object_pairs_hook=unique_object) for row in text.split("\n")]
            require(rows(payload) == rows(message[:-1]), "Unexpected batch decisions")
        else:
            require(payload == message[:-1], "Unexpected here-document")
        return here[1].rstrip()
    require(not batch, "Use a single command with a quoted batch here-document")
    producer, pipe, command = cmd.partition("|")
    require(pipe, "Missing literal stdin")
    words = literal(producer.rstrip(" \t"))
    require("\\" not in message and "%" not in message and not message.startswith("-")
            and (words == ["printf", message.replace("\n", r"\n")]
                 or (message.endswith("\n") and words == ["printf", r"%s\n", message[:-1]])),
            "Unexpected stdin producer")
    report["commands"] += 1
    report["stdin_producers"] += 1
    return command.lstrip(" \t")


def review_token(output):
    rows = [line.split("\t", 3) for line in output.splitlines() if line.startswith("REVIEW_NOTE\t")]
    require(len(rows) == 1 and len(rows[0]) == 4 and rows[0][2] == "UNTRUSTED", "Missing recovery note")
    token, text = rows[0][1], json.loads(rows[0][3])
    require(isinstance(text, str) and sha(text.encode()) == token, "Recovery token mismatch")
    return token


def inspect_codex(events, report):
    """Keep cost evidence even when the shared parser rejects the turn."""
    seen = set()
    escalations = set()
    wrapper = None
    for event in events:
        item = event.get("item", {})
        kind = item.get("type")
        if kind in (None, "reasoning", "agent_message"):
            continue
        identity = item["id"]
        require(isinstance(identity, str) and identity, "Missing Codex tool ID")
        if identity not in seen:
            seen.add(identity)
            # One exec wrapper and its one native command represent a single tool call.
            report["calls"] += not (kind == "command_execution" and wrapper)
            report["commands"] += kind == "command_execution"
            report["file_edits"] += kind == "file_change" or (kind == "tool_call" and item.get("tool") == "apply_patch")
            wrapper = kind == "tool_call" and item.get("tool") == "exec"
        if (item.get("sandbox_permissions") or item.get("justification")) and identity not in escalations:
            escalations.add(identity)
            report["approval_requests"] += 1
        if kind == "tool_call" and event["type"] == "item.completed":
            wrapper = False


def separate_discovery_question(events, steps, report):
    """Count Codex's native interview after discovery, keeping other turns strictly command-only."""
    at = next((i for i, ev in enumerate(events) if ev.get("item", {}).get("type") == "tool_call"
               and ev["item"].get("tool") == "request_user_input_async"), None)
    if at is None:
        return events
    question = events[at]
    commands = [event for event in events[:at] if event["type"] == "item.completed"
                and event["item"]["type"] == "command_execution"]
    require(len(steps) == 1 and len(steps[0].argv) >= 2 and Path(steps[0].argv[-2]).name == "discover.py"
            and steps[0].argv[-1] == "codex" and commands, "Unexpected discovery question")
    rows = commands[-1]["item"]["aggregated_output"].splitlines()
    require(rows == ["NONE"] or (rows and all(row.startswith("CANDIDATE ") for row in rows)),
            "Question without a choice")
    used = {ev.get("item", {}).get("id") for ev in events[:at]}
    ask = codex_wrapper(question, "request_user_input_async")
    require(question["type"] == "item.completed" and ask not in used, "Invalid native question")
    report["questions"] = 1
    rest = events[at + 1:]
    if rest and rest[0]["item"].get("tool") == "sleep":
        wait = codex_wrapper(rest[0], "sleep")
        require(wait not in used | {ask} and rest[0]["type"] == "item.started" and len(rest) >= 2
                and rest[1]["type"] == "item.completed" and codex_wrapper(rest[1], "sleep") == wait,
                "Invalid answer wait")
        report["answer_waits"] = 1
        rest = rest[2:]
    require(all(ev["item"]["type"] in ("reasoning", "agent_message") for ev in rest),
            "No further tools before an answer")
    report["expected_calls"] += report["questions"] + report["answer_waits"]
    return events[:at] + rest


def inspect_claude(events, final, report, expected_prompt):
    report["permission_denials"] = len(final.get("permission_denials") or [])
    for event in events[1:]:
        if event["type"] == "system" and event.get("subtype") == "api_retry":
            report["service_retries"] += 1
        if event["type"] == "user" and not event.get("isSynthetic"):
            for block in event["message"]["content"]:
                if block["type"] == "text":
                    require(expected_prompt and block["text"] == expected_prompt, "Unexpected Claude prompt")
                    expected_prompt = None
        if event["type"] == "assistant":
            for block in event["message"]["content"]:
                if block["type"] == "tool_use":
                    report["calls"] += 1
                    report["commands"] += block["name"] == "Bash"
                    report["file_edits"] += block["name"] in ("Write", "Edit", "MultiEdit", "NotebookEdit")
                    report["approval_requests"] += bool(block["input"].get("dangerouslyDisableSandbox"))


def project_prelude(events, path, cwd, report):
    """Count a host-mandated project read separately. Never whitelist an arbitrary shell prefix."""
    require(cwd and Path(path) == Path(cwd) / "CLAUDE.local.md" and not Path(path).is_symlink(),
            "Expected the fixture's local project rules")
    first = next((e["item"] for e in events if e["type"] == "item.started"
                  and e["item"]["type"] == "command_execution"), None)
    if not first:
        return None
    cmd = shell(("shell", first["command"], ""))
    for prelude in ("if test -f CLAUDE.local.md; then cat CLAUDE.local.md; fi", "cat CLAUDE.local.md"):
        if cmd == prelude or cmd.startswith((prelude + "; ", prelude + "\n", prelude + " && ")):
            tail = cmd[len(prelude):]
            rest = re.sub(r"^(?:; |\n| && )", "", tail)
            require(cmd == prelude or rest, "Truncated project read")
            raw = Path(path).read_bytes()
            require(raw and len(raw) <= 4096, "Missing or excessive mandatory guidance")
            report["project_commands"] = 2 if prelude.startswith("if ") else 1
            report["commands"] += report["project_commands"] - int(not rest)
            if not rest:
                report["expected_calls"] += 1
            return rest, raw.decode()


def same_invocation(actual, expected, cwd):
    """Limit flexible spelling to the same script and independent literal options."""
    if not cwd or actual[:1] != ["python3"] or expected[:1] != ["python3"]:
        return False

    def fields(args):
        flags = args[1] if args[1].startswith("-") else ""
        script = (Path(cwd) / args[2 if flags else 1]).resolve(strict=True)
        rest = args[3 if flags else 2:]
        if script.name == "mailbox.py":
            if not expected[1].startswith("-") and flags in ("-B", "-IB", "-ISB"):
                flags = ""
            if rest[:1] == ["--root"]:
                require((Path(cwd) / rest[1]).resolve(strict=True) == script.parent.parent, "Wrong SAMS folder")
                rest = rest[2:]
        # A flag plus its operand is indivisible. Preserve all positional arguments, including role order.
        index = next((i for i, word in enumerate(rest) if word.startswith("--")), len(rest))
        positional = rest[:index]
        options = []
        selected = []
        switches = {"--version", "--history", "--read", "--describe", "--pending", "--watcher", "--summary",
                    "--complete", "--permitted", "--stdin", "--audit", "--rearm", "--manual", "--apply", "--batch"}
        while index < len(rest):
            option = rest[index]
            if script.name == "mailbox.py" and positional == ["reply"] and not option.startswith("-"):
                # The public syntax places the ID after --self. Keep it bound to this command.
                positional.append(option)
                index += 1
                continue
            named = script.name == "sams_context.py" and positional == ["bind"]
            require(option.startswith("--") and (option != "--root" or named), "Unexpected positional argument")
            width = 1 if option in switches else 2
            if script.name == "mailbox.py" and positional == ["mark"] and option in ("--id", "--batch"):
                while index + width < len(rest) and not rest[index + width].startswith("-"):
                    width += 1
            require(index + width <= len(rest), "Missing operand")
            group = rest[index:index + width]
            if option == "--batch":
                group = [option, *(json.dumps(json.loads(row, object_pairs_hook=unique_object), sort_keys=True)
                                   for row in group[1:])]
            if script.name == "mailbox.py" and positional == ["mark"] and option == "--id":
                # The CLI extends a selection in encounter order, unlike independent options.
                selected.extend(group[1:])
            else:
                options.append(group)
            index += width
        return flags, script, positional, selected, sorted(options)

    try:
        return fields(actual) == fields(expected)
    except (OSError, RuntimeError) as exc:
        # A Codex trace may omit a per-command working directory. Never infer it from a plausible result.
        raise ValueError("Unverified command path in the declared working directory") from exc


def check_calls(calls, injected, steps, skill, cwd, report, expected_skill_args, portable_argv):
    guidance_commands = 0
    if skill is not None:
        require(calls, "Missing initial skill read")
        read = calls.pop(0)
        if read[0] in ("shell", "Bash"):
            guidance_commands = 1
            cmd = shell(read)
            count_chain(cmd, report)
            require(literal(cmd)[0] in ("cat", "sed"), "Unexpected skill command")
            read = read[0], cmd, read[2]
        report["guidance_bytes"] = check_guidance(read, injected, Path(skill), Path(cwd or Path.cwd()),
                                                  allow_bash=True, expected_skill_args=expected_skill_args)
        report["skill_reads"] = 1
        if read[0] == "Skill":
            report["skill_args_bytes"] = len(read[1].get("args", "").encode())
    report["output_bytes"] = sum(len(out.encode()) for _, _, out in calls)
    commands = []
    for index, call in enumerate(calls):
        step = steps[index] if index < len(steps) else None
        cmd = without_stdin(shell(call), step.stdin if step else None, report,
                            batch=step is not None and "--batch" in step.argv)
        count_chain(cmd, report)
        commands.append(cmd)
    require(len(calls) == len(steps), "Unexpected number of tools")
    require(report["calls"] == report["expected_calls"] and not report["file_edits"]
            and not report["approval_requests"], "Unexpected tool activity")
    require(report["commands"] == len(steps) + guidance_commands + report["project_commands"]
            + report["stdin_producers"], "Unexpected command count")
    for index, (cmd, step) in enumerate(zip(commands, steps)):
        argv = list(step.argv)
        if "{reviewed-note}" in argv:
            require(index and steps[index - 1].status == 1 and argv[-2:] == ["--reviewed-note", "{reviewed-note}"],
                    "Expected one recovery retry")
            argv[-1] = review_token(calls[index - 1][2])
        actual = literal(cmd)
        require(actual == argv or (portable_argv and same_invocation(actual, argv, cwd)),
                f"Unexpected command at step {index + 1}")
        out = calls[index][2]
        require(len(out.encode()) <= step.limit, f"Output exceeds budget at step {index + 1}")
        if calls[index][0] == "shell":
            out = codex_text(out)
        require(step.output(out) if callable(step.output) else step.output == out,
                f"Unexpected output at step {index + 1}")
    # Unvalidated calls may include source reads or unrelated probes.
    report["sams_commands"] = len(calls)


def check_effort(lines, runtime, steps, *, skill=None, cwd=None, expected_skill_args=None, project_file=None,
                 expected_prompt=None, portable_argv=False, discovery_questions=False):
    """Report observed effort, retaining counts on rejection.

    A supplied skill and Codex project file each require a verified read. Claude may echo
    expected_prompt once and pass declared skill arguments verbatim. Edit and approval
    counts cover explicit tool events only. Shell syntax is checked separately.
    """
    steps = list(steps)
    expected = len(steps) + int(skill is not None)
    errors = []
    report = dict(calls=0, expected_calls=expected, commands=0, errors=errors,
                  file_edits=0, approval_requests=0, permission_denials=0, skill_reads=None,
                  guidance_bytes=None, skill_args_bytes=0, output_bytes=None, usage=None,
                  project_bytes=0, project_commands=0, sams_commands=None, stdin_producers=0, questions=0,
                  answer_waits=0, service_retries=0)
    try:
        events, final, report["usage"] = read_trace(lines)
        if report["usage"] is None:
            errors.append("Missing or invalid runtime token counts")
        statuses = ([0] if skill is not None else []) + [step.status for step in steps]
        if runtime == "codex":
            inspect_codex(events, report)
            if discovery_questions:
                events = separate_discovery_question(events, steps, report)
            prelude = project_prelude(events, project_file, cwd, report) if project_file is not None else None
            require(project_file is None or prelude, "Missing mandatory project read")
            if prelude and not prelude[0]:
                statuses.insert(0, 0)
            require(final["type"] == "turn.completed", "Codex turn did not complete")
            calls, injected = codex_calls(events, expected_statuses=statuses)
            if prelude:
                rest, raw = prelude
                first = calls.pop(0)
                require(codex_text(first[2]).startswith(raw), "Wrong project guidance")
                if "\r\n" in first[2]:
                    raw = raw.replace("\n", "\r\n")
                report["project_bytes"] = len(raw.encode())
                require(report["project_bytes"] <= 4096, "Excessive project guidance")
                if rest:
                    require(skill, "Only the single skill read may follow project guidance")
                    calls.insert(0, ("shell", rest, first[2][len(raw):]))
                else:
                    require(first[2] == raw, "Extra project guidance")
            last = events[-1]
            answer = last.get("item", {})
            answered = (last["type"] == "item.completed" and answer.get("type") == "agent_message"
                        and answer.get("phase") in (None, "final_answer") and answer["text"].strip())
        else:
            require(runtime == "claude", "Unknown runtime")
            require(project_file is None, "Project prelude only supported for Codex")
            inspect_claude(events, final, report, expected_prompt)
            require(not report["service_retries"], "Service retry invalidates the cost comparison")
            calls, injected = claude_calls(events, final, expected_statuses=statuses)
            answered = final.get("result", "").strip()
        check_calls(calls, injected, steps, skill, cwd, report, expected_skill_args, portable_argv)
        if skill is None:
            report["skill_reads"] = 0
        require(answered, "Expected a visible final answer after tools")
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, RecursionError) as exc:
        errors.append(str(exc) if type(exc) is ValueError else "Malformed or incomplete evidence")
    report.update(ok=not errors, extra_calls=max(report["calls"] - report["expected_calls"], 0))
    return report
