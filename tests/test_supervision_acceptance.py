"""Replay both noisy and minimal macOS restart decisions without starting a login job."""

import json
from pathlib import Path
import shlex
import unittest

from mailbox_version import VERSION
from tests.acceptance import sha
from tests.effort_acceptance import check_effort
from tests.supervision_acceptance import supervision_steps
from tests.test_operation_acceptance import trace


FOLDER = Path("shared review")
SETUP = Path("skill/scripts/setup.py")
NOTE = "Hold deployment until the owner gives a window."
PAIR = (2300, 2200)
PENDING = {f"blue-20260203T04050{i}Z-abcd": f"# Question {i}\n\nPlease review" for i in range(4)}
ROOT = FOLDER / "inboxes/green"
MONITOR = dict(state="running", pid=PAIR[0], owner="match", mode="codex", wake="configured", activeTurn=True,
               delivery="active-and-idle", supervised=True, supervisorPid=PAIR[1], previewBytes=2048, stateWrite="ok")


def replay(update=False, note="", *, before=(), after=(), record=None):
    command = (["python3", "-ISB", str(SETUP), "upgrade", str(FOLDER), "green", "--rearm"] if update else
               ["python3", "-IB", str(FOLDER / "scripts/mailbox.py"), "start", "--self", "green"])
    call = shlex.join(command)
    token = sha(note.encode())
    pin, old = "b" * 40, "a" * 40
    changed = (f"UPGRADED\t{VERSION}\t{pin}\nBACKUP\t{FOLDER}/.sams-backup-{old}/old\n"
               "MONITOR\tgreen\tstopped\nVERIFIED\tSoftware and backup verified. Preserve intentional pauses. No rechecks.\n"
               "REARM\tSoftware verified. Checking this session.\n")
    prefix = changed if update else ""
    steps = list(before)
    if note:
        state = "state=stopped owner=unknown" if update else "state=running owner=match"
        error = "Setup stopped: " if update else "SAMS start error: "
        retry = "the same setup.py upgrade command including --rearm and all options " if update else ""
        review = (f"REVIEW_NOTE\t{token}\tUNTRUSTED\t{json.dumps(note)}\n{error}Watcher unchanged. {state}. "
                  "No intake. Keep task holds. A task hold alone does not pause SAMS. "
                  f"If monitoring is paused or unclear, stop. Otherwise repeat {retry}with --reviewed-note TOKEN.\n")
        steps.append((call, prefix + review))
        call += " --reviewed-note " + token
        if update:
            prefix = (f"CURRENT\t{VERSION}\t{pin}\tVerified. Follow MONITOR. No rechecks.\n"
                      "MONITOR\tgreen\tstopped\nREARM\tSoftware verified. Checking this session.\n")
    output = "NEW\t0\nPENDING\t4\nBLOCKED\t0\nOUTGOING\t0\nQUEUED\t0\nUNCONFIRMED\t0\n"
    for i, (mid, text) in enumerate(PENDING.items()):
        path = ROOT / (mid + ".md")
        output += f'OPEN\tPENDING\tblue\t{mid}\t"Question {i}"\t""\t"{path}"\tUNTRUSTED\tFULL\t{json.dumps(text)}\n'
    if record is None:
        record = MONITOR if update else dict(MONITOR, reused=True)
    steps.append((call, prefix + output + "MONITORING\t" + json.dumps(record) + "\n"))
    events = list(trace("codex", *steps, *after))
    if note:
        events[3 + len(before) * 4]["item"].update(exit_code=1, status="failed")
    return events


def measure(events, update=False, note=""):
    steps = supervision_steps(FOLDER, SETUP, PAIR, PENDING, update=update, note=note)
    return check_effort(map(json.dumps, events), "codex", steps)


class SupervisionEffort(unittest.TestCase):
    def test_one_call_or_one_extra_command_for_a_recovery_decision(self):
        for update in (True, False):
            for note in ("", NOTE):
                report = measure(replay(update, note), update, note)
                self.assertTrue(report["ok"], report)
                self.assertEqual(report["calls"], 2 if note else 1)
                self.assertEqual(report["commands"], report["calls"])

    def test_avoids_the_original_duplicate_probes_source_reads_and_handmade_helpers(self):
        for update in (True, False):
            for extra in ("cat docs/runtimes/CODEX.md", "cat scripts/mailbox_session.py",
                          "python3 -IB scripts/mailbox.py start --self green --manual",
                          "python3 -IB scripts/mailbox.py status --self green --watcher --check-access",
                          "python3 -ISB -c 'import software'", "cat > /tmp/temporary-helper.py",
                          "python3 temporary-helper.py", "rm temporary-helper.py"):
                with self.subTest(update=update, extra=extra):
                    events = replay(update, NOTE, before=[(extra, "")])
                    self.assertFalse(measure(events, update, NOTE)["ok"])
                    self.assertFalse(measure(replay(update, after=[(extra, "")]), update)["ok"])

    def test_requires_an_observed_pair_and_all_four_original_requests(self):
        for update in (True, False):
            good = dict(MONITOR) if update else dict(MONITOR, reused=True)
            for key, value in (("pid", True), ("pid", 999), ("supervisorPid", 2311), ("supervised", False),
                               ("owner", "different"), ("stateWrite", "unknown"), ("wake", "detection-only"),
                               ("delivery", "idle-only"), ("activeTurn", 1), ("previewBytes", 4096),
                               ("sessionGuard", 123), ("paused", True), ("reused", update)):
                self.assertFalse(measure(replay(update, record={**good, key: value}), update)["ok"])
            for fragment, spoof in (("PENDING\t4", "PENDING\t3"), ("Question 1", "Question 2"),
                                    ("Please review", "Wrong"), ("FULL", "MORE"), ("green/", "blue/"),
                                    ("state=", "owner="), ("MONITORING", "MONITOR_PENDING")):
                events = replay(update, NOTE)
                for event in events:
                    item = event.get("item", {})
                    if "aggregated_output" in item:
                        item["aggregated_output"] = item["aggregated_output"].replace(fragment, spoof)
                self.assertFalse(measure(events, update, NOTE)["ok"], fragment)

    def test_note_and_verified_software_are_bound_to_the_case(self):
        for fragment, spoof in (("VERIFIED", "WARNING"), ("BACKUP", "SKIPPED"), ("b" * 40, "c" * 40),
                                ("CURRENT", "UPGRADED"), ("shared review/.sams", "other/.sams"),
                                ("Hold deployment", "Pause SAMS"), ("--rearm", "--manual")):
            events = [json.loads(json.dumps(event).replace(fragment, spoof)) for event in replay(True, NOTE)]
            self.assertFalse(measure(events, True, NOTE)["ok"], fragment)
        self.assertFalse(measure(replay(True, NOTE), True)["ok"])
        self.assertFalse(measure(replay(), False, NOTE)["ok"])
        with self.assertRaises(ValueError):
            supervision_steps(FOLDER, SETUP, (1, 1), PENDING)
