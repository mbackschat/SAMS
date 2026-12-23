"""Install two isolated revisions for native watcher handoff checks."""

import json
from pathlib import Path
import runpy
import shutil


def install(folder):
    source = Path(__file__).resolve().parents[1]
    checkout = folder.parent / "trusted checkout"
    skill = Path("plugins/sams/skills/sams-setup")
    for path in (skill, Path("integrations")):
        shutil.copytree(source / path, checkout / path)
    software = runpy.run_path(str(checkout / skill / "scripts/software.py"))
    current = software["checkout"](source)
    older = dict(current)
    older["docs/PLAYBOOK.md"] += b"\nEarlier guide\n"
    pins = []
    for destination, files, key in ((checkout, current, "b"), (folder, older, "a")):
        for name, data in files.items():
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (destination / "scripts/notify_codex.py").chmod(0o755)
        pins.append(dict(commit=key * 40, sha256=software["digest"](files)))
    (checkout / skill / "scripts/software.json").write_text(json.dumps(pins))
    return checkout / "integrations"


def interrupt_or_send(adapters):
    """Force an interrupted move once and publish during the next handoff before the adapter restarts."""
    scripts = adapters.parent / "plugins/sams/skills/sams-setup/scripts"
    # Keep exercising the native PAUSE fallback for pre-maintenance installations.
    root = adapters.parent.parent / "shared folder"
    watcher = root / "scripts/watch_inbox.py"
    watcher.write_bytes(watcher.read_bytes().replace(b"MAINTENANCE_PROTOCOL = 1", b"MAINTENANCE_PROTOCOL = 0"))
    software = runpy.run_path(str(scripts / "software.py"))
    pins = json.loads((scripts / "software.json").read_bytes())
    pins[1]["sha256"] = software["digest"](software["checkout"](root))
    (scripts / "software.json").write_text(json.dumps(pins))
    (scripts / "setup.py").rename(scripts / "original.py")
    (scripts / "setup.py").write_text('''from pathlib import Path
import runpy, subprocess, sys
scripts = Path(__file__).parent
sys.path.insert(0, str(scripts))
import upgrade
root = Path(sys.argv[2])
move = upgrade.move
def interrupt(source, destination):
    move(source, destination)
    if source == root / "scripts" and not (scripts / "interrupted").exists():
        (scripts / "interrupted").touch()
        raise OSError("test interrupted move")
upgrade.move = interrupt
try:
    runpy.run_path(str(scripts / "original.py"), run_name="__main__")
except SystemExit as result:
    if result.code is None and not (scripts / "sent").exists():
        assert not (root / "state/green/watcher.json").exists()
        output = subprocess.check_output([sys.executable, "-B", root / "scripts/mailbox.py",
            "send", "--self", "blue", "--to", "green", "--subject", "PRIVATE_SUBJECT"],
            input=b"PRIVATE_PAYLOAD", timeout=5)
        (scripts / "sent").write_bytes(output.split()[1])
    raise
''')
    return scripts / "sent"
