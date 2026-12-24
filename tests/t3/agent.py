"""An ACP test participant. Accept only the known SAMS intake command."""
import json
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
import time

from isolation import require_trial

require_trial()
model = dict(id="model", name="Model", category="model", type="select", currentValue="default",
             options=[dict(name="Test model", value="default")])
root = Path("/tmp/exchange")
cli = ["python3", str(root / "scripts/mailbox.py"), "--root", str(root)]


def send(**fields):
    print(json.dumps(dict(jsonrpc="2.0", **fields)), flush=True)


def answer(prompt):
    if "SAMS_HOLD_TURN" in prompt and "SAMS notice only." not in prompt:
        Path("/tmp/busy").touch()
        deadline = time.monotonic() + 30
        while not Path("/tmp/release").exists():
            if time.monotonic() > deadline:
                raise TimeoutError
            time.sleep(0.1)
        return "released"
    if "SAMS notice only." not in prompt:
        return "initialized"
    assert "TEST_PAYLOAD" not in prompt
    prefix = cli + ["check", "--self", "green", "--describe", "--read", "--if-watcher"]
    command = next(shlex.split(line) for line in prompt.splitlines() if line.startswith("python3 "))
    assert command[:-1] == prefix and re.fullmatch("[0-9a-f]{32}", command[-1])
    preview = subprocess.check_output(prefix + [command[-1]], text=True, timeout=8)
    assert "FULL" in preview, "incomplete preview"
    message = re.search(r"blue-\d{8}T\d{6}Z-[a-z0-9]+", preview)[0]
    nonce = re.search(r"TEST_PAYLOAD_([a-z0-9]+)", preview)[1]
    result = subprocess.run(cli + ["reply", "--self", "green", message, "--complete"],
                            input="ACK_" + nonce, text=True, stdout=subprocess.PIPE,
                            timeout=8, check=True).stdout
    assert "SENT" in result and "MARKED" in result
    return "processed " + nonce


for line in sys.stdin:
    request = json.loads(line)
    if "id" not in request:
        continue
    if request["id"] == 801 and "method" not in request:
        Path("/tmp/answered").touch()
        continue
    method = request["method"]
    params = request.get("params", {})
    if method == "initialize":
        result = dict(protocolVersion=1, agentInfo=dict(name="trial", version="1"),
                      agentCapabilities={}, authMethods=[])
    elif method == "session/new":
        result = dict(sessionId=secrets.token_hex(12), configOptions=[model])
    elif method == "session/set_config_option":
        result = dict(configOptions=[model])
    elif method == "session/prompt":
        prompt = "\n".join(item.get("text", "") for item in params["prompt"])
        if "SAMS_WAIT_APPROVAL" in prompt and "SAMS notice only." not in prompt:
            send(id=801, method="session/request_permission", params=dict(
                sessionId=params["sessionId"],
                toolCall=dict(toolCallId="fixture", title="Approve the synthetic test?"),
                options=[dict(optionId="yes", name="Allow", kind="allow_once"),
                         dict(optionId="no", name="Deny", kind="reject_once")]))
            continue
        try:
            text = answer(prompt)
        except Exception as error:
            text = "failed " + type(error).__name__
        with Path("/tmp/turns").open("a") as out:
            print(params["sessionId"], text, file=out)
        send(method="session/update", params=dict(sessionId=params["sessionId"],
             update=dict(sessionUpdate="agent_message_chunk", content=dict(type="text", text=text))))
        result = dict(stopReason="end_turn")
    else:
        send(id=request["id"], error=dict(code=-32601, message="Method not found"))
        continue
    send(id=request["id"], result=result)
