"""Exercise a resident replica watcher after its original Python installation disappears."""

from contextlib import contextmanager
import os
from pathlib import Path
import select
import subprocess
import sys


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
