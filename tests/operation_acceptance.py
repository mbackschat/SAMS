"""Verify one unfiltered CLI turn for a disposable a/b exchange."""

import argparse
import json
from pathlib import Path
import shlex

from tests.acceptance import require
from tests.setup_acceptance import LITERAL_COMMAND, claude_calls, codex_calls
from mailbox_entries import ID
from mailbox_permit import SCOPE


SESSION_ACTIONS = ("status", "manual", "start", "resume", "reuse", "pause")
BUDGETS = {"decision": 0, "empty": 1, "reply": 2, "permitted": 2, **dict.fromkeys(SESSION_ACTIONS, 1)}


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


def check_rows(rows, reply, *, permitted=False, sender="a", who="b"):
    count = int(reply)
    if permitted:
        hint = f"{SCOPE} Use stdin and the full ID with the same CLI\treply --self {who} ID --complete --permitted"
        require(len(rows) == 8 and rows[6] in (f"OWNER_PERMIT\t{scope}\t{hint}" for scope in ("all", "from=" + sender)),
                "Missing local permit for the sender")
        rows = rows[:6] + rows[7:]
    require(len(rows) == 6 + count and rows[:6] == [
        f"NEW\t{count}", f"PENDING\t{count}", "BLOCKED\t0", "OUTGOING\t0", "QUEUED\t0", "UNCONFIRMED\t0"
    ], "Unexpected check counts or changes")
    if reply:
        fields = rows[6].split("\t")
        require(len(fields) == 9 and fields[:3] == ["CHANGE", "NEW", sender]
                and fields[4].startswith(f"Message #1 from {sender} with subject ") and fields[6:8] == ["UNTRUSTED", "FULL"],
                "Expected one fully previewed request")
        mid = fields[3]
        path = Path(json.loads(fields[5]))
        preview = json.loads(fields[8])
        require(isinstance(preview, str), "Expected a text preview")
        parts = preview.split("\n\n", 2)
        require(ID.fullmatch(mid) and mid.startswith(sender + "-") and path.parts[-3:] == ("inboxes", who, mid + ".md")
                and len(parts) == 3 and parts[2].strip() and parts[1].splitlines()[:3] == [
                    f"- Message ID: `{mid}`", f"- From: `{sender}`", f"- To: `{who}`"],
                "Request ID does not match preview")
        return mid, path.parents[2]


def check_reply(call, mid, root, permitted):
    option = " --permitted" if permitted else ""
    require(command(call) == rf"printf 'PONG\n' | python3 scripts/mailbox.py reply --self b {mid} --complete{option}",
            "Expected one PONG reply completing the checked request")
    rows = call[2].splitlines()
    require(len(rows) == 2 and rows[1] == f"MARKED\t{mid}\tcompleted", "Expected completion of the checked request")
    sent = rows[0].split("\t")
    require(len(sent) == 3 and sent[0] == "SENT" and ID.fullmatch(sent[1]) and sent[1].startswith("b-")
            and Path(sent[2]) == root / "inboxes" / "a" / (sent[1] + ".md"), "Expected matching SENT to a")


def check_session(runtime, operation, cmd, output, *, script="scripts/mailbox.py", who="b",
                  sender="a", incoming=False, interactive=False):
    """Check one verified action. A completed Codex command cannot prove a new resident job."""
    action = "start" if operation in ("reuse", "manual") else operation
    flags = {"status": ["--watcher"], "manual": ["--manual"]}.get(operation, [])
    require(operation in SESSION_ACTIONS and LITERAL_COMMAND.fullmatch(cmd)
            and shlex.split(cmd) == ["python3", "-IB", script, action, "--self", who, *flags],
            "Expected one unwrapped session command")
    require(len(output.encode()) <= (9216 if incoming else 1024), "Excess session output")
    rows = output.splitlines()
    if operation == "pause":
        require(rows == ["PAUSED\tstopped"], "Pause unverified")
        return
    if operation == "status":
        require(len(rows) == 1, "Expected only watcher status")
        record = json.loads(rows[0])
    else:
        check_rows(rows[:-1], incoming, who=who, sender=sender)
        if operation == "manual":
            require(rows[-1] == "MANUAL\tstopped", "Unexpected monitoring on manual startup")
            return
        require(rows[-1].startswith("MONITORING\t"), "Missing monitoring proof")
        record = json.loads(rows[-1].split("\t", 1)[1])
        require(isinstance(record, dict) and record.get("stateWrite") == "ok"
                and record.get("reused", False) is (operation == "reuse"), "Wrong access or reuse evidence")
        require(runtime != "codex" or interactive or operation == "reuse", "Expected a resident Codex command")
    require(isinstance(record, dict) and record.get("mode") == runtime and record.get("state") == "running"
            and record.get("owner") == "match" and record.get("wake") == "configured"
            and not record.get("paused") and not record.get("restartRequired"), "Unverified session")
    pids = record.get("pid"), record.get("sessionGuard" if runtime == "codex" else "waiterPid")
    require(all(type(pid) is int and pid > 0 for pid in pids) and pids[0] != pids[1], "Missing live pair")
    if runtime == "codex":
        require((record.get("delivery") == "active-and-idle" and record.get("activeTurn") is True
                 and not record.get("queueOnlyReason"))
                or (record.get("delivery") == "idle-only" and record.get("queueOnlyReason")
                    and not record.get("activeTurn")), "Inconsistent Codex delivery")
    else:
        require(record.get("waiterMode") == "continuous", "Missing continuous Claude waiter")
    return record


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
        calls, _ = claude_calls(events, final)
        answered = final.get("result", "").strip()
    expected = BUDGETS[operation]
    require(len(calls) == expected, f"Expected {expected} tool calls for {operation}")
    if operation == "decision":
        require(answered, "Expected a visible decision")
    elif operation in SESSION_ACTIONS:
        check_session(runtime, operation, command(calls[0]), calls[0][2])
    else:
        require(command(calls[0]) == "python3 scripts/mailbox.py check --self b --describe --read",
                "Expected one described check with a preview for b")
        permitted = operation == "permitted"
        result = check_rows(calls[0][2].splitlines(), operation != "empty", permitted=permitted)
        if result:
            check_reply(calls[1], *result, permitted)
    usage = {key: value for key, value in final["usage"].items()
             if key.endswith("_tokens") and type(value) is int and value >= 0}
    require({"input_tokens", "output_tokens"} <= usage.keys(), "Missing runtime token counts")
    return {"calls": len(calls), "output_bytes": sum(len(output.encode()) for _, _, output in calls), "usage": usage}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", choices=("codex", "claude"), required=True)
    parser.add_argument("--operation", choices=tuple(BUDGETS), required=True)
    parser.add_argument("trace", type=Path, help="unfiltered JSONL from one turn")
    args = parser.parse_args()
    try:
        with args.trace.open(encoding="utf-8") as lines:
            print(json.dumps(check_operation(lines, args.runtime, args.operation), sort_keys=True))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError) as exc:
        parser.exit(1, f"Operation acceptance failed: {exc}\n")
