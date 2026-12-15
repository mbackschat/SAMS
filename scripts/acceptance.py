"""Read-only cross-check for the disposable two-way test in docs/ACCEPTANCE.md."""

import argparse
import hashlib
import json
from pathlib import Path
import re


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tool_inputs(event):
    """Keep agent actions separate from paths printed by SAMS or quoted in responses."""
    if event["type"] == "item.completed":
        item = event["item"]
        if item["type"] == "command_execution":
            yield item["command"]
    elif event["type"] == "assistant":
        for block in event["message"]["content"]:
            if block["type"] == "tool_use":
                args = block["input"]
                for field in ("command", "file_path", "path"):
                    if field in args:
                        yield args[field]


def review_trace(who, lines):
    """Flag explicit peer lookups in a routine blue/green CLI test transcript."""
    peer = {"blue": "green", "green": "blue"}[who]
    lookup = re.compile(
        rf"\b(?:inboxes|state)/{peer}\b|\b(?:MESSAGE_LOG\.md|receipts\.jsonl)\b"
        rf"|--self(?:=|\s+)['\"]?{peer}\b|\binboxes/?(?=$|[\s'\";|*])"
        r"|(?:^|[;&|'\"\n])\s*(?:find|tree|rg\s+--files|ls\s+-\w*R\w*)(?:\s|$|['\"])")
    count = 0
    ran_cli = False
    for number, line in enumerate(lines, 1):
        for action in tool_inputs(json.loads(line)):
            count += 1
            ran_cli = ran_cli or "mailbox.py" in action
            if lookup.search(action):
                raise ValueError(f"{who}: review direct lookup in {getattr(lines, 'name', 'trace')} on line {number}")
    require(ran_cli, f"{who}: no mailbox.py evidence in trace")
    return count


def verify(root):
    messages = {}
    receipts = {}
    for recipient, sender in (("blue", "green"), ("green", "blue")):
        folder = root / "inboxes" / recipient
        log = (folder / "MESSAGE_LOG.md").read_bytes()
        rows = log.splitlines(keepends=True)
        require(len(rows) == 2 and log.endswith(b"\n"), f"{recipient}: expected two complete entries")
        for row in rows:
            key = row.decode().split(" | ")[1]
            require(re.fullmatch(sender + r"-[a-zA-Z0-9_-]+", key) and key not in messages,
                    f"{recipient}: wrong sender or duplicate ID")
            name = key + ".md"
            require(row.endswith(f"]({name})\n".encode()), f"{key}: wrong index link")
            payload = (folder / name).read_bytes()
            header, _, body = payload.partition(b"\n\n- Message ID:")
            require(header.startswith(b"# ") and body, f"{key}: missing header")
            fields, _, text = body.partition(b"\n\n")
            require(text.strip(), f"{key}: missing body")
            fields = ("- Message ID:" + fields.decode()).splitlines()
            for field, value in (("Message ID", key), ("From", sender), ("To", recipient)):
                require(f"- {field}: `{value}`" in fields, f"{key}: wrong {field}")
            messages[key] = (sender, recipient, fields, row, sha(payload))
        state = root / "state"
        active = json.loads((state / f"{recipient}.json").read_bytes())
        require(active["intake"] == {"through": len(log), "sha256": sha(log)}, f"{recipient}: incomplete intake")
        require(not active["incoming"] and not active["outgoing"], f"{recipient}: outstanding work")
        data = (state / recipient / "receipts.jsonl").read_bytes()
        require(sha(data) == active["receiptsSha256"], f"{recipient}: receipt digest mismatch")
        for line in data.splitlines():
            item = json.loads(line)
            key = (recipient, item["direction"], item["id"])
            require(key not in receipts, f"{recipient}: duplicate receipt")
            receipts[key] = item

    requests = set()
    replies = set()
    for key, (sender, recipient, fields, row, checksum) in messages.items():
        sent = receipts.pop((sender, "outgoing", key))
        taken = receipts.pop((recipient, "incoming", key))
        require(sent["status"] == "published" and sent["line"].encode() == row, f"{key}: publication mismatch")
        require(taken["status"] == "completed" and taken["entrySha256"] == sha(row), f"{key}: incomplete delivery")
        require(sent["files"] == taken["files"] == {key + ".md": checksum}, f"{key}: payload mismatch")
        parents = [line for line in fields if line.startswith("- In reply to:")]
        thread = [line for line in fields if line.startswith("- Thread:")]
        if not parents:
            requests.add(key)
            parent = key
        else:
            parent = parents[0].removeprefix("- In reply to: `").removesuffix("`")
            require(parents == [f"- In reply to: `{parent}`"] and messages[parent][0] == recipient,
                    f"{key}: wrong reply target")
            replies.add(parent)
        require(thread == [f"- Thread: `{parent}`"], f"{key}: wrong thread")
    require(not receipts and replies == requests and len(requests) == 2
            and {messages[key][0] for key in requests} == {"blue", "green"}, "Expected one round trip each way")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="disposable local blue/green exchange")
    for who in ("blue", "green"):
        parser.add_argument(f"--{who}-trace", type=Path, action="append", default=[],
                            help=f"review a routine {who} CLI turn in JSONL (repeatable)")
    args = parser.parse_args()
    try:
        verify(args.root)
        for who, traces in (("blue", args.blue_trace), ("green", args.green_trace)):
            for path in traces:
                with path.open(encoding="utf-8") as lines:
                    count = review_trace(who, lines)
                print(f"{who}: screened {count} tool inputs in {path.name}")
    except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
        parser.exit(1, f"Acceptance failed: {exc}\n")
    print("PASS: two threads, four unique messages, eight matched receipts, no outstanding work")
