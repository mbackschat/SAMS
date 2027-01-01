"""Verify the tool budget for a confirmed, nonmonitoring SAMS setup."""

import argparse
import json
from pathlib import Path
import re
import shlex

from tests.acceptance import require


SKILL_LIMIT = 4096
SETUP_LIMIT = 1024

# Accept literal POSIX shell words, including quoted paths. Reject syntax that can run or expand other commands.
WORD = r"""(?:[\w./:=,+%@-]|'[^'\n]*'|"[^"\\$`\n]*"|\\[^\n])+"""
LITERAL_COMMAND = re.compile(rf"{WORD}(?:[ \t]+{WORD})*")


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON field")
    return obj


def invalid_number(value):
    raise ValueError("Invalid JSON number")


def read_trace(lines):
    events = [json.loads(line, object_pairs_hook=unique_object, parse_constant=invalid_number) for line in lines]
    require(events and all(isinstance(ev, dict) for ev in events), "Missing or malformed trace")
    for field in ("thread_id", "turn_id", "session_id"):
        identities = {event[field] for event in events if field in event}
        require(len(identities) <= 1 and all(isinstance(value, str) and value for value in identities),
                "Inconsistent runtime identity")
    final = events.pop()
    require("item" not in final and "message" not in final, "Tool data on turn completion")
    usage = final.get("usage")
    if isinstance(usage, dict):
        tokens = {k: v for k, v in usage.items() if k.endswith("_tokens")}
        if {"input_tokens", "output_tokens"} <= tokens.keys() and all(
                type(value) is int and value >= 0 for value in tokens.values()):
            return events, final, tokens
    return events, final, None


def codex_text(output):
    """Compare PTY text with LF originals. Byte budgets apply to the unmodified output."""
    rest = output.replace("\r\n", "")
    require("\r" not in rest and ("\r\n" not in output or "\n" not in rest), "Mixed terminal line endings")
    return output.replace("\r\n", "\n")


def argv(command):
    command = command.strip(" \t")
    require(LITERAL_COMMAND.fullmatch(command), "Expected one literal shell command")
    words = shlex.split(command)
    if len(words) == 3 and words[0] in ("/bin/sh", "/bin/bash", "/bin/zsh") and words[1] in ("-c", "-lc"):
        command = words[2].strip(" \t")
        require(LITERAL_COMMAND.fullmatch(command), "Expected one literal shell command")
        return shlex.split(command)
    return words


def codex_wrapper(event, name):
    item = event["item"]
    require(item["type"] == "tool_call" and item["tool"] == name
            and item.keys() <= {"id", "type", "tool", "status"}, "Unexpected or opaque Codex tool")
    status = "completed" if event["type"] == "item.completed" else "in_progress"
    require(item.get("status", status) == status, "Unexpected Codex wrapper status")
    return item["id"]


def codex_calls(events, *, expected_statuses=()):
    calls = []
    pending = {}
    seen = {}
    commands = {}
    outputs = {}
    turn = False
    for index, event in enumerate(events):
        kind = event["type"]
        if kind in ("thread.started", "turn.started"):
            require("item" not in event and not turn and (not index or kind == "turn.started"),
                    "Invalid Codex turn metadata")
            turn = kind == "turn.started"
            continue
        require(kind in ("item.started", "item.updated", "item.completed"), "Unexpected Codex event: " + kind)
        item = event["item"]
        tool = item["type"]
        require(tool != "error", "Codex reported a diagnostic. Check the original trace before comparing costs.")
        require(turn, "Expected Codex turn start")
        if tool in ("agent_message", "reasoning"):
            require(not {"command", "aggregated_output", "exit_code", "tool"}.intersection(item),
                    "Tool data on Codex message")
            if "id" in item:
                identity = item["id"]
                require(identity not in pending and seen.setdefault(identity, tool) == tool,
                        "Codex item changed type")
            continue
        identity = item["id"]
        require(isinstance(identity, str) and identity, "Missing Codex tool ID")
        require(not item.get("sandbox_permissions") and not item.get("justification"), "Unexpected escalation")
        if tool == "command_execution":
            require(not {"argv", "arguments", "cwd", "workdir", "env", "tool"}.intersection(item),
                    "Unverified Codex execution parameters")
            if kind != "item.completed":
                require(item.get("status", "in_progress") == "in_progress" and item.get("exit_code") is None,
                        "Premature Codex command result")
            command = commands.setdefault(identity, item["command"])
            require(item["command"] == command, "Codex command changed during execution")
            if "aggregated_output" in item:
                require(item["aggregated_output"].startswith(outputs.get(identity, "")),
                        "Codex output changed during execution")
                outputs[identity] = item["aggregated_output"]
        else:
            codex_wrapper(event, "exec")
        if kind == "item.started":
            require(identity not in seen and identity not in pending, "Repeated Codex item")
            require(not pending or (tool == "command_execution" and len(pending) == 1
                                    and next(iter(pending.values())) == ("tool_call", len(calls))),
                    "Overlapping Codex tools")
            pending[identity] = (tool, len(calls))
            continue
        require(identity in pending and pending[identity][0] == tool, "Unpaired Codex item")
        if kind == "item.updated":
            continue
        _, before = pending.pop(identity)
        seen[identity] = tool
        if tool == "tool_call":
            require(len(calls) == before + 1 and not pending, "Expected exactly one command per Codex exec")
        else:
            status = expected_statuses[len(calls)] if len(calls) < len(expected_statuses) else 0
            require(item["status"] == ("failed" if status else "completed")
                    and type(item["exit_code"]) is int and item["exit_code"] == status, "Unexpected Codex command status")
            calls.append(("shell", item["command"], item["aggregated_output"]))
    require(turn and not pending, "Missing Codex turn or unfinished tool call")
    return calls, ""


def claude_result(content):
    if isinstance(content, str):
        return content
    require(all(block["type"] == "text" for block in content), "Non-text Claude tool output")
    return "\n".join(block["text"] for block in content)


def claude_calls(events, final, *, expected_statuses=()):
    require(events and events[0]["type"] == "system" and events[0]["subtype"] == "init", "Missing Claude init")
    require(not final.get("permission_denials"), "Claude denied a tool. Check the blocked operation in the original trace.")
    require(final["type"] == "result" and final["subtype"] == "success" and not final["is_error"]
            and final.get("stop_reason") in (None, "end_turn"),
            "Claude turn did not complete successfully")
    calls = []
    pending = None
    injected = ""
    seen = set()
    for index, event in enumerate(events):
        kind = event["type"]
        if not index or kind == "rate_limit_event" or (kind == "system" and event["subtype"] == "thinking_tokens"):
            require("message" not in event and "tool_use_result" not in event, "Tool data on Claude metadata")
            continue
        require(kind in ("assistant", "user") and not event.get("parent_tool_use_id"), "Unexpected Claude event")
        result = event.get("tool_use_result")
        if isinstance(result, dict):
            require(not result.get("interrupted") and not result.get("backgroundTaskId"), "Unfinished Claude command")
        if kind == "assistant":
            require(event["message"].get("stop_reason") not in ("max_tokens", "model_context_window_exceeded"),
                    "Truncated Claude message")
        for block in event["message"]["content"]:
            block_type = block["type"]
            if kind == "assistant" and block_type == "tool_use":
                name = block["name"]
                require(name in ("Read", "Skill", "Bash"), "Unexpected Claude tool: " + name)
                require(isinstance(block["id"], str) and block["id"], "Missing Claude tool ID")
                require(not block["input"].get("dangerouslyDisableSandbox"), "Unexpected Claude escalation")
                require(pending is None and block["id"] not in seen, "Overlapping or repeated Claude tools")
                pending = block
                seen.add(block["id"])
            elif kind == "user" and block_type == "tool_result":
                require(pending and pending["id"] == block["tool_use_id"], "Unpaired Claude tool result")
                status = expected_statuses[len(calls)] if len(calls) < len(expected_statuses) else 0
                output = claude_result(block["content"])
                require(block.get("is_error", False) is bool(status)
                        and (not status or output.startswith(f"Exit code {status}\n")), "Unexpected Claude tool status")
                if pending["name"] == "Bash" and result is not None:
                    if isinstance(result, dict):
                        data = result["stdout"] + result["stderr"]
                        require(output == data or (not data and output == "(Bash completed with no output)"),
                                "Inconsistent Claude output")
                    else:
                        require(status and result == "Error: " + output, "Unexpected Claude error detail")
                calls.append((pending["name"], pending["input"], output))
                pending = None
            elif kind == "user" and block_type == "text" and event.get("isSynthetic"):
                require(not injected and not pending and len(calls) == 1 and calls[0][0] == "Skill",
                        "Unexpected injected Claude guidance")
                injected = block["text"]
            else:
                require((kind == "assistant" and block_type in ("text", "thinking", "redacted_thinking"))
                        or (kind == "user" and block_type == "text" and not pending and not calls),
                        "Unexpected Claude message content")
    require(pending is None, "Unfinished Claude tool call")
    return calls, injected


def check_guidance(call, injected, skill, cwd, *, allow_bash=False, expected_skill_args=None):
    """Verify the installed skill and count any observed guidance, including Claude injection."""
    skill = skill.resolve()
    raw_guide = skill.read_bytes()
    require(len(raw_guide) <= SKILL_LIMIT, f"Skill exceeds {SKILL_LIMIT} bytes")
    guide = raw_guide.decode("utf-8")

    def path(value):
        return (cwd / value).resolve()

    guidance_bytes = None
    if call is not None:
        name, args, guidance = call
        if name == "Skill":
            prefix, _, body = injected.partition("\n\n")
            _, metadata, body_text = guide.split("---", 2)
            expected = body_text.lstrip()
            name = "sams-setup"
            require(f"name: {name}" in metadata.splitlines() and args["skill"] in (name, "sams:" + name)
                    and prefix.startswith("Base directory for this skill: ")
                    and path(prefix.removeprefix("Base directory for this skill: ")) == skill.parent,
                    "Expected the selected skill's loaded guidance")
            require(guidance in (f"Launching skill: {name}", f"Launching skill: sams:{name}"),
                    "Unexpected Claude skill launch result")
            argument = args.get("args", "")
            require(expected and isinstance(argument, str), "Invalid Claude skill input")
            if argument:
                allowed = (expected_skill_args,) if isinstance(expected_skill_args, str) else expected_skill_args
                require(allowed and argument in allowed and body == expected + "\n\nARGUMENTS: " + argument,
                        "Unexpected Claude skill arguments")
                injected = injected.removesuffix(argument)
            else:
                require(body.strip() == expected.strip(), "Extra Claude skill input")
        elif name == "Read":
            require(path(args["file_path"]) == skill, "Expected one read of the selected SKILL.md")
            # Claude Read may number the empty line after a terminal newline.
            rows = [line.lstrip(" ") for line in guidance.splitlines()]
            expected = [f"{i}\t{line}" for i, line in enumerate(guide.split("\n"), 1)]
            require(guidance == guide or rows == expected or (guide.endswith("\n") and rows == expected[:-1]),
                    "Expected the full skill text")
        else:
            require(name == "shell" or (allow_bash and name == "Bash"), "Unexpected call before setup")
            read = argv(args)
            # Claude Bash strips the terminal newline, unlike Codex command output.
            complete = codex_text(guidance) == guide if name == "shell" else guidance in (guide, guide.removesuffix("\n"))
            require((len(read) == 2 and read[0] == "cat"
                     or len(read) == 4 and read[:2] == ["sed", "-n"] and re.fullmatch(r"1,\d+p", read[2]))
                    and path(read[-1]) == skill and complete, "Expected one read of the full SKILL.md")
        guidance_bytes = len((guidance + injected).encode("utf-8"))
        require(guidance_bytes <= SKILL_LIMIT, f"Skill guidance exceeds {SKILL_LIMIT} bytes")
    return guidance_bytes


def check_setup(lines, runtime, operation, skill, cwd):
    events, final, usage = read_trace(lines)
    require(usage, "Missing or invalid runtime token counts")
    if runtime == "codex":
        require(final["type"] == "turn.completed", "Codex turn did not complete")
        calls, injected = codex_calls(events)
    else:
        require(runtime == "claude", "Unknown runtime")
        calls, injected = claude_calls(events, final)
    require(1 <= len(calls) <= 2, "Expected one setup call with at most one skill read")
    skill = skill.resolve()
    guidance_bytes = check_guidance(calls[0] if len(calls) == 2 else None, injected, skill, cwd)

    command_name, command, output = calls[-1]
    setup_bytes = len(output.encode("utf-8"))
    if command_name == "Bash":
        require(not command.get("run_in_background"), "Expected foreground setup")
        command = command["command"]
    else:
        require(command_name == "shell", "Expected one setup command")
        output = codex_text(output)
    words = argv(command)
    require("--download" not in words, "Expected local setup without a download request")
    helper = skill.parent / "scripts" / "setup.py"
    require(len(words) >= 4 and words[:2] == ["python3", "-ISB"] and (cwd / words[2]).resolve() == helper.resolve()
            and words[3] == operation, "Expected the requested setup helper command")
    if operation == "upgrade":
        require(len(words) == 6 and all(not arg.startswith("-") for arg in words[4:]),
                "Expected one folder and participant")
        require(output.startswith("UPGRADED\t") and "\nBACKUP\t" in output and "\nVERIFIED\t" in output,
                "Expected a verified software replacement")
    else:
        require(any(words[i:i+2] == ["--monitor", "off"] for i in range(len(words)))
                and words.count("--monitor") == 1, "Expected explicit monitoring opt-out")
        require(output.startswith("FOLDER_ONLY\t"), "Expected FOLDER_ONLY on the first output line")
    require(setup_bytes <= SETUP_LIMIT, f"Setup output exceeds {SETUP_LIMIT} bytes")
    return {"calls": len(calls), "guidance_bytes": guidance_bytes, "setup_bytes": setup_bytes, "usage": usage}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", choices=("codex", "claude"), required=True)
    parser.add_argument("--operation", choices=("create", "join", "upgrade"), required=True)
    parser.add_argument("--skill", type=Path, required=True, help="installed SKILL.md used in the trial")
    parser.add_argument("--cwd", type=Path, default=Path.cwd(), help="agent working directory for relative paths")
    parser.add_argument("trace", type=Path, help="unfiltered JSONL from the agent's setup turn")
    args = parser.parse_args()
    try:
        with args.trace.open(encoding="utf-8") as lines:
            print(json.dumps(check_setup(lines, args.runtime, args.operation, args.skill, args.cwd), sort_keys=True))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError) as exc:
        parser.exit(1, f"Setup acceptance failed: {exc}\n")
