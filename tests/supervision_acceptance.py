"""Declare a turn for the disposable four-request macOS login job in test_codex_busy."""

import json
from pathlib import Path

from mailbox_version import VERSION
from tests.acceptance import require, sha
from tests.effort_acceptance import Step, unique_object


def supervision_steps(folder, setup, pair, pending, *, update=False, note="", resident=None, upgrade_only=False):
    """Match the observed worker and parent independently of agent output.

    The setup fixture pins a -> b. Pair comes from a process check and pending
    maps IDs to original text. A supplied resident CLI must retain its live pair.
    """
    folder = Path(folder)
    require(len(pair) == 2 and all(type(pid) is int and pid > 0 for pid in pair)
            and pair[0] != pair[1], "Need both independently verified PIDs")
    require(len(pending) == 4, "Expected four pending requests")
    require(resident in (None, "codex", "claude"), "Unexpected resident runtime")
    role, peer = ("b", "a") if resident else ("green", "blue")
    pin = "b" * 40
    backup = folder / (".sams-backup-" + "a" * 40) / "old"
    command = (("python3", "-ISB", str(setup), "upgrade", str(folder), role, "--rearm") if update else
               ("python3", "-IB", str(folder / "scripts/mailbox.py"), "start", "--self", role))

    def prefix(retry):
        if not update:
            return []
        rows = [f"CURRENT\t{VERSION}\t{pin}\tVerified. Follow MONITOR. No rechecks."] if retry else [
            f"UPGRADED\t{VERSION}\t{pin}", f"BACKUP\t{backup}"]
        if resident:
            if not retry:
                rows.append(f"RESUMED\t{role}")
            suffix = "\tidle-only\tqueue-only" if resident == "codex" else ""
            rows.append(f"MONITOR\t{role}\trunning\t{resident}\tmatch\tconfigured{suffix}")
        else:
            rows.append("MONITOR\tgreen\tstopped")
        if not retry:
            rows.append("VERIFIED\tSoftware and backup. Keep pauses. No rechecks.")
        return [*rows, "REARM\tChecking."]

    if upgrade_only:
        require(update and not note, "Expected a standalone software update")
        return (Step(command[:-1], lambda out: out.splitlines() == prefix(False)[:-1]),)

    def review(text):
        if resident == "claude":
            text = text.removeprefix("Exit code 1\n")
        rows = text.splitlines()
        intro = prefix(False)
        header = "Setup stopped: " if update else "SAMS start error: "
        state = "state=stopped owner=unknown" if update and not resident else "state=running owner=match"
        retry = "the same setup.py upgrade command including --rearm and all options " if update else ""
        error = (header + f"Watcher unchanged. {state}. No intake. Keep task holds. "
                 "A task hold alone does not pause SAMS. If monitoring is paused or unclear, stop. "
                 f"Otherwise repeat {retry}with --reviewed-note TOKEN.")
        expected = f"REVIEW_NOTE\t{sha(note.encode())}\tUNTRUSTED\t{json.dumps(note, ensure_ascii=False)}"
        # stdout and stderr can arrive in either order.
        return rows[:-2] == intro and set(rows[-2:]) == {error, expected}

    def ready(text):
        rows = text.splitlines()
        lead = [*prefix(bool(note)), "NEW\t0", "PENDING\t4", "BLOCKED\t0",
                "OUTGOING\t0", "QUEUED\t0", "UNCONFIRMED\t0"]
        require(rows[:len(lead)] == lead and len(rows) == len(lead) + 5, "Unexpected recovery results")
        expected = set()
        for mid, body in pending.items():
            path = folder / "inboxes" / role / (mid + ".md")
            subject = body.splitlines()[0].removeprefix("# ")
            expected.add("\t".join(("OPEN", "PENDING", peer, mid, json.dumps(subject), '""',
                                    json.dumps(str(path)), "UNTRUSTED", "FULL", json.dumps(body))))
        require(set(rows[len(lead):-1]) == expected, "Pending work changed")
        label, record = rows[-1].split("\t", 1)
        require(label == "MONITORING", "Missing monitoring proof")
        data = json.loads(record, object_pairs_hook=unique_object)
        fields = dict(state="running", pid=pair[0], owner="match", mode=resident or "codex", wake="configured",
                      stateWrite="ok")
        if resident == "claude":
            fields.update(waiterPid=pair[1], waiterMode="continuous")
        elif resident == "codex":
            fields.update(sessionGuard=pair[1], delivery="idle-only", queueOnlyReason="queue-only")
        else:
            fields.update(activeTurn=True, delivery="active-and-idle", supervised=True, supervisorPid=pair[1],
                          previewBytes=2048)
        if resident or not update:
            fields["reused"] = True
        return data == fields and all(type(data[k]) is type(v) for k, v in fields.items())

    if not note:
        return (Step(command, ready, limit=2048),)
    return (Step(command, review, status=1),
            Step((*command, "--reviewed-note", "{reviewed-note}"), ready, limit=2048))
