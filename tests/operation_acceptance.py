"""Verify one unfiltered CLI turn for a disposable a/b exchange."""

import argparse
import json
from pathlib import Path
import shlex

from tests.acceptance import require
from tests.setup_acceptance import LITERAL_COMMAND, claude_calls, codex_calls
from mailbox_entries import ID


def command(call):
    name, args, _ = call
    if name == "Bash":
        require(not args.get("run_in_background"), "Expected foreground Bash")
        return args["command"]
    require(name == "shell", "Expected only shell commands")
    # Unwrap the runtime's shell once. Only the exact PONG pipeline below may contain a pipe.
    words = shlex.split(args)
    if len(words) == 3 and words[0] in ("/bin/sh", "/bin/bash", "/bin/zsh") and words[1] in ("-c", "-lc"):
        # Codex can double-quote the pipeline and escape the backslash in printf.
        if LITERAL_COMMAND.fullmatch(args) or args == f"{words[0]} {words[1]} {json.dumps(words[2])}":
            return words[2]
    return args


def check_intake(call, reply):
    require(command(call) == "python3 scripts/mailbox.py check --self b --describe --read",
            "Expected one described check with a preview for b")
    rows = call[2].splitlines()
    count = int(reply)
    require(len(rows) == 6 + count and rows[:6] == [
        f"NEW\t{count}", f"PENDING\t{count}", "BLOCKED\t0", "OUTGOING\t0", "QUEUED\t0", "UNCONFIRMED\t0"
    ], "Unexpected check counts or changes")
    if reply:
        fields = rows[6].split("\t")
        require(len(fields) == 9 and fields[:3] == ["CHANGE", "NEW", "a"]
                and fields[4].startswith("Message #1 from a with subject ") and fields[6:8] == ["UNTRUSTED", "FULL"],
                "Expected one fully previewed request from a")
        mid = fields[3]
        path = Path(json.loads(fields[5]))
        preview = json.loads(fields[8])
        require(isinstance(preview, str), "Expected a text preview")
        parts = preview.split("\n\n", 2)
        require(ID.fullmatch(mid) and mid.startswith("a-") and path.parts[-3:] == ("inboxes", "b", mid + ".md")
                and len(parts) == 3 and parts[2].strip() and parts[1].splitlines()[:3] == [
                    f"- Message ID: `{mid}`", "- From: `a`", "- To: `b`"],
                "Request ID does not match preview")
        return mid, path.parents[2]


def check_reply(call, mid, root):
    require(command(call) == rf"printf 'PONG\n' | python3 scripts/mailbox.py reply --self b {mid} --complete",
            "Expected one PONG reply completing the checked request")
    rows = call[2].splitlines()
    require(len(rows) == 2 and rows[1] == f"MARKED\t{mid}\tcompleted", "Expected completion of the checked request")
    sent = rows[0].split("\t")
    require(len(sent) == 3 and sent[0] == "SENT" and ID.fullmatch(sent[1]) and sent[1].startswith("b-")
            and Path(sent[2]) == root / "inboxes" / "a" / (sent[1] + ".md"), "Expected matching SENT to a")


def check_operation(lines, runtime, operation):
    events = [json.loads(line) for line in lines]
    require(events, "Empty operation trace")
    final = events.pop()
    if runtime == "codex":
        require(final["type"] == "turn.completed", "Codex turn did not complete")
        calls, _ = codex_calls(events)
        answered = any(event["type"] == "item.completed" and event["item"]["type"] == "agent_message"
                       and event["item"]["text"].strip() for event in events)
    else:
        require(final["type"] == "result" and final["subtype"] == "success" and not final["is_error"]
                and not final.get("permission_denials"), "Claude turn did not complete successfully")
        calls, _ = claude_calls(events)
        answered = final.get("result", "").strip()
    expected = {"decision": 0, "empty": 1, "reply": 2}[operation]
    require(len(calls) == expected, f"Expected {expected} tool calls for {operation}")
    if operation == "decision":
        require(answered, "Expected a visible decision")
    elif operation == "empty":
        check_intake(calls[0], False)
    else:
        mid, root = check_intake(calls[0], True)
        check_reply(calls[1], mid, root)
    usage = {key: value for key, value in final["usage"].items()
             if key.endswith("_tokens") and type(value) is int and value >= 0}
    require({"input_tokens", "output_tokens"} <= usage.keys(), "Missing runtime token counts")
    return {"calls": len(calls), "output_bytes": sum(len(output.encode()) for _, _, output in calls), "usage": usage}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", choices=("codex", "claude"), required=True)
    parser.add_argument("--operation", choices=("reply", "empty", "decision"), required=True)
    parser.add_argument("trace", type=Path, help="unfiltered JSONL from one turn")
    args = parser.parse_args()
    try:
        with args.trace.open(encoding="utf-8") as lines:
            print(json.dumps(check_operation(lines, args.runtime, args.operation), sort_keys=True))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError) as exc:
        parser.exit(1, f"Operation acceptance failed: {exc}\n")
