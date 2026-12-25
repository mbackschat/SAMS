"""Print setup pins for verified SAMS revisions. Run from the repository root."""

import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins/sams/skills/sams-setup/scripts"))
from software import FILES, HERE, checkout, digest, revision


def pin(ref):
    if not re.fullmatch(r"v\d+\.\d+\.\d+|[0-9a-f]{40}", ref):
        raise SystemExit("Supply a release tag or full verified commit")
    commit = subprocess.check_output(["git", "rev-parse", ref + "^{commit}"], cwd=ROOT, text=True).strip()
    result = dict(commit=commit, sha256=digest(revision(ROOT, commit)))
    if ref.startswith("v"):
        result["tag"] = ref
    return result


def check_previous(pins):
    """Keep folders installed between releases eligible for a verified upgrade."""
    base = "refs/remotes/origin/main"
    if subprocess.run(["git", "merge-base", "--is-ancestor", base, "HEAD"], cwd=ROOT,
                      stderr=subprocess.DEVNULL).returncode:
        return
    path = (HERE / "software.json").relative_to(ROOT)
    previous = json.loads(subprocess.check_output(["git", "show", f"{base}:{path}"], cwd=ROOT))
    missing = [item["commit"] for item in previous if item not in pins]
    if missing:
        raise SystemExit("Missing published setup pins from origin/main: " + ", ".join(missing))


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        pins = json.loads((HERE / "software.json").read_bytes())
        current = checkout(ROOT)
        if set(current) != set(FILES):
            raise SystemExit("Incomplete current software. Restore the missing files before pinning.")
        if not pins or pins[0]["sha256"] != digest(current):
            raise SystemExit("Default pin differs from checkout. Refresh before distributing the skill.")
        if any(pin(item.get("tag", item["commit"])) != item for item in pins):
            raise SystemExit("Software pins differ from their trusted Git revisions.")
        check_previous(pins)
        print("Verified setup pins and offline installation source")
        sys.exit(0)
    if not sys.argv[1:]:
        raise SystemExit("Supply the default revision followed by any compatible pins")
    print(json.dumps([pin(ref) for ref in sys.argv[1:]], indent=2))
