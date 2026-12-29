"""Exercise managed replica starts and resident watchers across Python upgrades."""

from contextlib import contextmanager
import os
import json
from pathlib import Path
import select
import subprocess
import sys
import time
import uuid


def managed_start(test, root, key):
    mailbox = ["python3", "-IB", str(Path(__file__).resolve().parents[1] / "scripts/mailbox.py"), "--root", root]
    home = root.parent
    queue = home / "codex"
    queue.write_text('#!/bin/sh\nif [ "$2" = "--help" ]; then echo --resume; else echo duplicate > "$HOME/queued"; fi\n')
    queue.chmod(0o700)
    env = dict(PATH=str(home) + os.pathsep + os.environ["PATH"], HOME=str(home), CODEX_THREAD_ID=str(uuid.uuid4()),
               GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file")
    wrong = subprocess.run([*mailbox, "start", "--self", "alice", "--queue-only"], env=env,
                           text=True, capture_output=True, timeout=5)
    test.assertEqual(wrong.returncode, 1)
    test.assertIn("bound participant", wrong.stderr)
    with subprocess.Popen([*mailbox, "start", "--self", root.name, "--queue-only"], env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0) as job:
        try:
            output = ""
            deadline = time.monotonic() + 35
            while "MONITORING\t" not in output:
                test.assertTrue(select.select([job.stdout], [], [], max(0, deadline - time.monotonic()))[0], output)
                line = job.stdout.readline()
                if not line:
                    test.fail(job.communicate(timeout=5))
                output += line.decode()
            test.assertIn("NEW\t1", output)
            test.assertIn("FULL", output)
            test.assertIn(key, output)
            test.assertEqual(json.loads(output.split("MONITORING\t")[1])["sessionGuard"], job.pid)
            test.assertFalse((home / "queued").exists())
            stop = subprocess.check_output([*mailbox, "pause", "--self", root.name], env=env, text=True, timeout=10)
            test.assertIn("PAUSED\tstopped", stop)
            test.assertEqual(job.wait(timeout=5), 0)
        finally:
            if job.poll() is None:
                job.terminate()


@contextmanager
def idle_without_stdlib(test, root):
    command = ["python3", "-ISB", __file__, "--root", root, "--recipient", root.name,
               "--after-state", "--interval", "30", "--until-notice"]
    with subprocess.Popen(command, env=dict(HOME=str(root.parent), PATH=os.environ["PATH"]),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as job:
        try:
            test.assertTrue(select.select([job.stdout], [], [], 15)[0], "First scan timed out")
            test.assertEqual(job.stdout.readline(), "idle\n")
            yield
            out, err = job.communicate("\n", timeout=15)
            test.assertEqual(job.returncode, 0, err)
            test.assertEqual(out.count("INBOX_CHANGED\t"), 1, (out, err))
        finally:
            if job.poll() is None:
                job.kill()


if __name__ == "__main__":
    scripts = str(Path(__file__).resolve().parents[1] / "scripts")
    sys.path.insert(0, scripts)
    import watch_inbox

    def wait(events, interval):
        # Keep loaded modules and the conversation, but lose the old minor's library.
        sys.path[:] = [scripts]
        print("idle", flush=True)
        input()

    watch_inbox.wait_for_change = wait
    sys.exit(watch_inbox.main())
