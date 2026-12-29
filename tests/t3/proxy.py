"""Translate stdio to the disposable server's loopback MCP endpoint."""
import base64
import hashlib
import json
import secrets
import signal
import subprocess
import sys
import urllib.parse as url
import urllib.request as http

from isolation import require_trial

require_trial()
# Terminal Ctrl-C reaches the whole bridge group, including this stand-in proxy.
signal.signal(signal.SIGINT, signal.SIG_DFL)
origin = "http://localhost:3773"


def post(path, payload, form=False):
    content = url.urlencode(payload) if form else json.dumps(payload)
    mime = "application/x-www-form-urlencoded" if form else "application/json"
    req = http.Request(origin + path, content.encode(), {"Content-Type": mime})
    with http.urlopen(req, timeout=10) as response:
        return json.load(response)


def authorize():
    callback = "http://localhost:51234/callback"
    client = post("/oauth/mcp/register", dict(client_name="SAMS test",
                  redirect_uris=[callback], grant_types=["authorization_code", "refresh_token"],
                  token_endpoint_auth_method="none"))["client_id"]
    pairing = json.loads(subprocess.check_output(
        ["t3", "auth", "pairing", "create", "--json"], timeout=15))["credential"]
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_hex(16)
    params = dict(client_id=client, redirect_uri=callback, resource=origin + "/mcp")
    approval = post("/oauth/mcp/decision",
                    dict(authorization=dict(**params, state=state, response_type="code",
                                            code_challenge_method="S256", code_challenge=challenge),
                         decision=dict(_tag="pairing-code", access="approval-required", code=pairing)))
    target = url.urlsplit(approval["redirectTo"])
    assert target._replace(query="").geturl() == callback
    values = url.parse_qs(target.query)
    assert values["state"] == [state] and values["iss"] == [origin]
    token = post("/oauth/mcp/token", dict(**params, grant_type="authorization_code",
                 code_verifier=verifier, code=values["code"][0]), form=True)
    print("Approved local MCP test client", file=sys.stderr)
    return token["access_token"]


headers = {"Authorization": "Bearer " + authorize(), "Content-Type": "application/json",
           "Accept": "application/json, text/event-stream"}
for line in sys.stdin.buffer:
    request = json.loads(line)
    with http.urlopen(http.Request(origin + "/mcp", line, headers), timeout=12) as response:
        if session := response.headers.get("Mcp-Session-Id"):
            headers["Mcp-Session-Id"] = session
        if "id" not in request:
            continue
        if response.headers.get_content_type() == "text/event-stream":
            raw = next(item[5:] for item in response if item.startswith(b"data:") and item[5:].strip())
            result = json.loads(raw)
        else:
            result = json.load(response)
        if request["method"] == "initialize":
            headers["MCP-Protocol-Version"] = result["result"]["protocolVersion"]
        if "error" in result or result["result"].get("isError"):
            error = result.get("error") or result["result"].get("structuredContent") or {}
            print("MCP failed:", request["params"].get("name"), error.get("code"), file=sys.stderr)
        print(json.dumps(result), flush=True)
