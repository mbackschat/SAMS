"""Measure one complete CLI turn against an independently declared SAMS workflow."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shlex
from typing import Callable, Optional, Sequence, Union

from tests.acceptance import require, sha
from tests.setup_acceptance import LITERAL_COMMAND, check_guidance, claude_calls, codex_calls


@dataclass(frozen=True)
class Step:
    """Expect a literal argv, exact output or predicate on visible text, and optional literal stdin."""

    argv: Sequence[str]
    output: Union[str, Callable[[str], bool]]
    limit: int = 1024
    stdin: Optional[str] = None
    status: int = 0


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON field")
    return obj


def invalid_number(value):
    raise ValueError("Invalid JSON number")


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


def extra_commands(cmd):
    """Count simple chains for diagnostics only. Unsupported syntax still fails literal validation."""
    parts = re.split(r"[;&|\n]+", cmd)
    if len(parts) > 1 and all(LITERAL_COMMAND.fullmatch(part.strip(" \t")) for part in parts):
        return len(parts) - 1
    return 0


def without_stdin(cmd, message, report):
    if message is None:
        return cmd
    # Match the entire quoted here-document, including the first closing delimiter.
    head, _, body = cmd.partition("\n")
    here = re.fullmatch(r"""(.+?)\s*<<\s*(['"])([A-Za-z_]\w*)\2""", head)
    if here:
        marker = here[3]
        require(message.endswith("\n") and marker not in message.split("\n")
                and body in (message + marker, message + marker + "\n"), "Unexpected here-document")
        return here[1].rstrip()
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
    commands = {}
    outputs = {}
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
        if kind == "tool_call":
            if event["type"] == "item.completed":
                wrapper = False
            require(item.keys() <= {"id", "type", "tool", "status"}, "Opaque Codex tool wrapper")
            status = "completed" if event["type"] == "item.completed" else "in_progress"
            require(item.get("status", status) == status, "Unexpected Codex wrapper status")
        if kind == "command_execution":
            if event["type"] != "item.completed":
                require(item.get("status", "in_progress") == "in_progress" and item.get("exit_code") is None,
                        "Premature Codex command result")
            command = commands.setdefault(identity, item["command"])
            require(item["command"] == command, "Codex command changed during execution")
            if "aggregated_output" in item:
                require(item["aggregated_output"].startswith(outputs.get(identity, "")),
                        "Codex output changed during execution")
                outputs[identity] = item["aggregated_output"]
    require(not escalations, "Unexpected escalation")
    turn = int(events[0]["type"] == "thread.started")
    require(events[turn]["type"] == "turn.started" and all(e["type"].startswith("item.") for e in events[turn + 1:]),
            "Expected one complete Codex turn")


def inspect_claude(events, final, report, expected_prompt):
    require(events[0]["type"] == "system" and events[0]["subtype"] == "init", "Missing Claude init")
    report["permission_denials"] = len(final.get("permission_denials") or [])
    for event in events[1:]:
        require(event["type"] != "system" or event["subtype"] != "init", "Repeated Claude init")
        result = event.get("tool_use_result")
        if isinstance(result, dict):
            require(not result.get("interrupted") and not result.get("backgroundTaskId"), "Unfinished Claude command")
        if event["type"] == "user" and not event.get("isSynthetic"):
            for block in event["message"]["content"]:
                if block["type"] == "text":
                    require(expected_prompt and block["text"] == expected_prompt, "Unexpected Claude prompt")
                    expected_prompt = None
        if event["type"] == "assistant":
            require(event["message"].get("stop_reason") not in ("max_tokens", "model_context_window_exceeded"),
                    "Truncated Claude message")
            for block in event["message"]["content"]:
                if block["type"] == "tool_use":
                    report["calls"] += 1
                    report["commands"] += block["name"] == "Bash"
                    report["file_edits"] += block["name"] in ("Write", "Edit", "MultiEdit", "NotebookEdit")
                    report["approval_requests"] += bool(block["input"].get("dangerouslyDisableSandbox"))
                    require(isinstance(block["id"], str) and block["id"], "Missing Claude tool ID")
    require(final.get("stop_reason") in (None, "end_turn"), "Incomplete Claude result")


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
        if cmd == prelude or cmd.startswith((prelude + "; ", prelude + "\n")):
            tail = cmd[len(prelude):]
            rest = tail[1:] if tail.startswith("\n") else tail.removeprefix("; ")
            require(cmd == prelude or rest, "Truncated project read")
            raw = Path(path).read_bytes()
            require(raw and len(raw) <= 4096, "Missing or excessive mandatory guidance")
            report["project_bytes"] = len(raw)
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
        switches = {"--history", "--read", "--describe", "--pending", "--watcher", "--summary",
                    "--complete", "--permitted", "--stdin", "--audit", "--rearm", "--manual"}
        while index < len(rest):
            option = rest[index]
            require(option.startswith("--") and option != "--root", "Unexpected positional argument")
            width = 1 if option in switches else 2
            require(index + width <= len(rest), "Missing operand")
            options.append(rest[index:index + width])
            index += width
        return flags, script, positional, sorted(options)

    return fields(actual) == fields(expected)


def check_calls(calls, injected, steps, skill, cwd, report, expected_skill_args, portable_argv):
    if skill is not None:
        require(calls, "Missing initial skill read")
        read = calls.pop(0)
        if read[0] in ("shell", "Bash"):
            cmd = shell(read)
            report["commands"] += extra_commands(cmd)
            require(literal(cmd)[0] in ("cat", "sed"), "Unexpected skill command")
            read = read[0], cmd, read[2]
        report["guidance_bytes"] = check_guidance(read, injected, Path(skill), Path(cwd or Path.cwd()),
                                                  exact=True, expected_skill_args=expected_skill_args)
        report["skill_reads"] = 1
        if read[0] == "Skill":
            report["skill_args_bytes"] = len(read[1].get("args", "").encode())
    report["output_bytes"] = sum(len(out.encode()) for _, _, out in calls)
    report["sams_commands"] = len(calls)
    commands = []
    for index, call in enumerate(calls):
        message = steps[index].stdin if index < len(steps) else None
        cmd = without_stdin(shell(call), message, report)
        report["commands"] += extra_commands(cmd)
        commands.append(cmd)
    require(len(calls) == len(steps), "Unexpected number of tools")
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
        if calls[index][0] == "shell" and "\r\n" in out:
            # A Codex PTY may translate every LF. Charge the exact bytes before comparing content.
            rest = out.replace("\r\n", "")
            require("\r" not in rest and "\n" not in rest, "Mixed terminal line endings")
            out = out.replace("\r\n", "\n")
        require(step.output(out) if callable(step.output) else step.output == out,
                f"Unexpected output at step {index + 1}")


def check_effort(lines, runtime, steps, *, skill=None, cwd=None, expected_skill_args=None, project_file=None,
                 expected_prompt=None, portable_argv=False):
    """Report observed effort, retaining counts on rejection.

    A supplied skill and Codex project file each require a verified read. Claude may echo
    expected_prompt once and pass declared skill arguments verbatim. Edit and approval
    counts cover explicit tool events only. Shell syntax is checked separately.
    """
    steps = list(steps)
    expected = len(steps) + int(skill is not None)
    errors = []
    report = dict(calls=0, expected_calls=expected, commands=0, errors=errors,
                  file_edits=0, approval_requests=0, permission_denials=0, skill_reads=0,
                  guidance_bytes=None, skill_args_bytes=0, output_bytes=None, usage=None,
                  project_bytes=0, project_commands=0, sams_commands=None, stdin_producers=0)
    try:
        events = [json.loads(line, object_pairs_hook=unique_object, parse_constant=invalid_number) for line in lines]
        require(events and all(isinstance(ev, dict) for ev in events), "Missing or malformed trace")
        for field in ("thread_id", "turn_id", "session_id"):
            identities = {event[field] for event in events if field in event}
            require(len(identities) <= 1 and all(isinstance(value, str) and value for value in identities),
                    "Inconsistent runtime identity")
        final = events.pop()
        usage = final.get("usage")
        if isinstance(usage, dict):
            tokens = {k: v for k, v in usage.items() if k.endswith("_tokens")}
            if {"input_tokens", "output_tokens"} <= tokens.keys() and all(
                    type(value) is int and value >= 0 for value in tokens.values()):
                report["usage"] = tokens
        if report["usage"] is None:
            errors.append("Missing or invalid runtime token counts")
        statuses = ([0] if skill is not None else []) + [step.status for step in steps]
        if runtime == "codex":
            inspect_codex(events, report)
            prelude = project_prelude(events, project_file, cwd, report) if project_file is not None else None
            require(project_file is None or prelude, "Missing mandatory project read")
            if prelude and not prelude[0]:
                statuses.insert(0, 0)
            require(final["type"] == "turn.completed", "Codex turn did not complete")
            calls, injected = codex_calls(events, expected_statuses=statuses)
            if prelude:
                rest, raw = prelude
                first = calls.pop(0)
                require(first[2].startswith(raw), "Wrong project guidance")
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
            calls, injected = claude_calls(events, final, expected_statuses=statuses)
            answered = final.get("result", "").strip()
        check_calls(calls, injected, steps, skill, cwd, report, expected_skill_args, portable_argv)
        require(answered, "Expected a visible final answer after tools")
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, RecursionError) as exc:
        errors.append(str(exc) if type(exc) is ValueError else "Malformed or incomplete evidence")
    report.update(ok=not errors, extra_calls=max(report["calls"] - report["expected_calls"], 0))
    return report
