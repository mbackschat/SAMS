# WebSocket client for Codex CLI

Only the Codex CLI adapter uses this dependency. To notify a busy thread, SAMS checks the local daemon’s Unix socket and requests the current turn ID without its contents. It addresses that exact turn with the same inbox notice used for idle delivery. The notice includes a guarded check command and local folder references. Message text, subjects and attachments stay out of it.

The client uses no internet endpoint or proxy. The Codex CLI and the selected SAMS transport have their own network requirements. Idle-only delivery uses `codex queue`. Claude Code, Pi, OpenCode, T3 and ordinary mailbox operations do not load this client. Both plugin marketplaces distribute the same directory.

## What ships

| Item | Evidence |
|---|---|
| Upstream | [websockets 17.4 on PyPI](https://pypi.org/project/websockets/17.4/#files), Python 3.11+ |
| File | [websockets-17.4-py3-none-any.whl](websockets-17.4-py3-none-any.whl), an unmodified ZIP of Python sources and package metadata |
| SHA-256 | `c6bd2c9781915592b209160d0f017d4c7c82ad53075e6b0c24d2a89299e7f9e9` |
| License | [BSD-3-Clause](LICENSE) |
| Publisher | [PyPI publish attestation](https://pypi.org/integrity/websockets/17.4/websockets-17.4-py3-none-any.whl/provenance) for [python-websockets/websockets](https://github.com/python-websockets/websockets), GitHub Actions `release.yml` |

The [loader](https://github.com/mbackschat/SAMS/blob/main/scripts/codex_client.py) reads the wheel from the current Codex profile, verifies the pinned digest and imports the synchronous client from those same bytes. It installs nothing, runs no package entry point and writes no Python environment into conversations. The archive includes C source for optional acceleration, with no compiled extension. SAMS uses the Python implementation.

## Review and reproduction

The review compared the wheel with PyPI’s release digest and the subject of its PyPI-verified attestation. It checked the license, archive inventory, record hashes, import path, proxy behavior and Unix connection code. The comparison relied on PyPI’s signature verification. It did not independently verify the signing chain.

The [upstream changelog](https://websockets.readthedocs.io/en/stable/project/changelog.html) identifies a fragment limit fixed in 17.4. No matching advisory for this wheel appeared in the [GitHub Advisory Database](https://github.com/advisories?query=ecosystem%3Apip+affects%3Awebsockets), [OSV](https://osv.dev/list?ecosystem=PyPI&q=websockets) or [PyPI release metadata](https://pypi.org/pypi/websockets/17.4/json) at review. This screening is limited to the reviewed version and use. It cannot guarantee the absence of defects.

From a trusted checkout, inspect the archive with `python3 -m zipfile -l plugins/sams/vendor/websockets-17.4-py3-none-any.whl`. Run `nice -n 10 python3 -B -m unittest tests.test_codex_client` for offline verification. On a mismatch, keep idle delivery and replace the plugin from a trusted source. Never bypass the integrity check.
