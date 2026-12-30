"""Opt-in signed-in model trials. Keep all traces and disposable profiles out of the checkout."""

import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time

from sams_context import SESSION_ENV, session_id
from tests import SCRIPTS
from tests.acceptance import require, sha
from tests.effort_acceptance import check_effort
from tests.extended_cases import EXTENDED_CASES, context, context_prompt, prepare_extended
from tests.monitored_trials import MONITORED, MonitoredTurn
from tests.workflow_cases import CASES, Fixture, prepare


WORKFLOWS = CASES + EXTENDED_CASES + MONITORED
PROJECT_RULE = ("For SAMS, use sams-setup for all ordinary work, including messages, moves, updates and watchers. "
                "Use bindings only for explicit conversation aliases and permit only for standing permissions. "
                "After required project instructions, read that skill alone and run the requested action without preliminary probes.")
SCRIPTS_SUFFIXES = {".py", ".sh", ".rb", ".js", ".cjs", ".mjs", ".ps1", ".ts", ".zsh", ".bash", ".pl"}


def programs(root):
    """Keep immutable trees intact and check executable content throughout the trial."""
    result = {}
    for path in root.rglob("*"):
        info = path.lstat()
        key = path.relative_to(root)
        if stat.S_ISLNK(info.st_mode):
            result[key] = ("link", os.readlink(path))
        elif stat.S_ISREG(info.st_mode):
            immutable = key.parts[0] in ("market", "project") or any(
                name in key.parts for name in (".claude", ".codex", ".agents"))
            if not immutable and path.suffix not in SCRIPTS_SUFFIXES and not info.st_mode & 0o111:
                with path.open("rb") as f:
                    if f.read(2) != b"#!":
                        continue
            result[key] = ("file", sha(path.read_bytes()))
    return result


def client_session(runtime, event):
    if runtime == "codex":
        require(event["type"] == "thread.started", "Missing Codex thread")
        return session_id(event.get("thread_id"))
    require(event["type"] == "system" and event["subtype"] == "init", "Missing Claude session")
    return session_id(event.get("session_id"))


class Trial:
    def __init__(self, directory, runtime, name, *, plain=False, shortcut=False, project_rule=False, rule_only=False):
        require(name in WORKFLOWS and runtime in SESSION_ENV, "Unknown trial")
        selected = [route for route, enabled in (("plain", plain), ("shortcut", shortcut),
                                                ("project-rule", project_rule), ("rule-only", rule_only)) if enabled]
        require(len(selected) <= 1, "Choose only one route")
        self.base = directory / "case"
        self.base.mkdir(mode=0o700)
        self.runtime, self.name = runtime, name
        self.route = selected[0] if selected else "project"
        self.plugin = self.base / "market/plugins/sams"
        self.session = self.local = None
        self.rules = {}
        self.named = name.startswith("context-")
        self.fallback = name == "join-shared-manual"
        require(not (shortcut and self.fallback), "No native shortcut for this guide")
        self.monitor = None
        if name in MONITORED:
            self.monitor = MonitoredTurn(self.base, runtime, name)
            self.cwd, self.env = self.monitor.fixture.project, self.monitor.fixture.env
            self.guide = self.monitor.fixture.skill / "SKILL.md"
            self.prompt = self.monitor.prompt
            if plain or shortcut:
                self.prompt = f"My SAMS role is b in {self.monitor.root}. " + self.prompt
            self.case = None
        elif self.named:
            # Seed bindings only once the real session has identified itself.
            self.fixture = Fixture(self.base)
            self.fixture.seed(*self.fixture.create)
            self.cwd, self.env = self.fixture.project, self.fixture.env
            self.guide = self.plugin / "skills/bindings/SKILL.md"
            self.prompt = context_prompt(self.base, runtime, name.removeprefix("context-"))
            self.case = None
        else:
            factory = prepare if name in CASES else prepare_extended
            self.case = factory(name, runtime, self.base)
            self.cwd, self.env, self.prompt = self.case.cwd, self.case.env, self.case.prompt
            self.guide = self.case.skill or self.plugin / "skills/sams-setup/SKILL.md"
        if shortcut:
            sigil = "$" if runtime == "codex" else "/"
            self.prompt = f"{sigil}sams:{self.guide.parent.name} {self.prompt}"
        elif not plain:
            guide = self.cwd / ("AGENTS.md" if runtime == "codex" else "CLAUDE.md")
            rule = PROJECT_RULE if rule_only or project_rule else f"For SAMS, follow {self.guide}."
            if project_rule:
                rule += f" Guide for this project: {self.guide}."
            rule += " Work in the supplied test folders only.\n"
            if self.monitor:
                rule += f"Your SAMS role is b in {self.monitor.root}.\n"
            if runtime == "codex":
                self.local = self.cwd / "CLAUDE.local.md"
                self.rules[self.local] = b"Synthetic SAMS test project.\n"
                rule = "First read CLAUDE.local.md. " + rule
            self.rules[guide] = rule.encode()
            for path, data in self.rules.items():
                with path.open("xb") as f:
                    f.write(data)
        if runtime == "codex" and not self.fallback:
            skills = self.cwd / ".agents/skills"
            skills.mkdir(parents=True)
            for skill in ("bindings", "permit", "sams-setup"):
                (skills / skill).symlink_to(self.plugin / "skills" / skill, target_is_directory=True)
        self.guide_bytes = self.guide.read_bytes()
        self.expected = programs(self.base)
        # Compare trials across temporary roots even when two guides have the same size.
        market = sorted((p.as_posix(), data) for p, data in self.expected.items() if p.parts[0] == "market")
        self.identity = dict(runtime=runtime, workflow=name, route=self.route,
                             skill_file_bytes=len(self.guide_bytes), guide_sha256=sha(self.guide_bytes),
                             market_sha256=sha(json.dumps(market).encode()), rule_bytes=sum(map(len, self.rules.values())))
        if self.named or name.startswith(("create-", "join-")) and name != "join-shared-manual":
            copies = {Path("Beta" if self.named else "Review") / path.relative_to("market"): value
                      for path, value in self.expected.items() if path.parent == Path("market/scripts")}
            self.expected.update(copies)
        if self.monitor and self.monitor.update:
            backup = self.monitor.backup.relative_to(self.base)
            for path, data in list(self.expected.items()):
                if path.parent == Path("Review/scripts"):
                    self.expected[backup / "scripts" / path.name] = data
                    self.expected[path] = self.expected[Path("market/scripts") / path.name]

    def on_start(self, event, pid=None):
        require(self.session is None, "Duplicate client start")
        self.session = client_session(self.runtime, event)
        if self.monitor:
            require(type(pid) is int and pid > 0, "Client process missing")
            self.case = self.monitor.bind(self.session, pid)
        if self.named:
            self.env[SESSION_ENV[self.runtime]] = self.session
            self.case = context(self.fixture, self.runtime, self.name.removeprefix("context-"))

    def verify_programs(self):
        require(programs(self.base) == self.expected, "Unexpected program creation, removal or change")

    def skill_arguments(self):
        """Allow the original prompt or the task's literal operands in a native permit call."""
        target = f"{self.base}/Review as b"
        if self.name not in ("permit", "permissions", "revoke"):
            return (self.prompt,)
        verbs = ("permissions", "show permissions") if self.name == "permissions" else (self.name,)
        operands = tuple(verb + word + target for verb in verbs for word in (" ", " for "))
        return (self.prompt, *operands, target) if self.name == "permit" else (self.prompt, *operands)

    def measure(self, lines, status):
        require(self.case is not None, "No client session for this case")
        guide = None if self.route == "shortcut" else self.guide
        report = check_effort(lines, self.runtime, self.case.steps, skill=guide, cwd=self.cwd,
                              expected_skill_args=self.skill_arguments(), expected_prompt=self.prompt, project_file=self.local,
                              portable_argv=True, discovery_questions=self.name in (
                                  "discover-none", "discover-single", "discover-ambiguous"))
        report.update(self.identity, status=status, independent=False)
        if status != 0:
            report["errors"].append("Client process failed")
        try:
            require(self.session and client_session(self.runtime, json.loads(lines[0])) == self.session,
                    "Missing or changed client session")
            self.verify_programs()
            require(self.guide.read_bytes() == self.guide_bytes, "Trial guidance changed")
            for path, original in self.rules.items():
                require(path.read_bytes() == original, "Project guidance changed")
            # Named-case snapshots include the instructions, as they are bound after startup.
            if not self.named:
                for path in self.rules:
                    path.unlink()
            self.case.verify()
            report["independent"] = True
        except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
            report["errors"].append(f"Independent check failed: {exc}")
        report["ok"] = not report["errors"] and report["independent"]
        return report


def launcher(trial):
    """Use the CLI's existing sign-in and direct SAMS operations to a disposable home."""
    env = {key: os.environ[key] for key in ("PATH", "TMPDIR", "LANG", "USER", "LOGNAME", "SHELL", "TERM")
           if key in os.environ}
    env.update(trial.env)
    for name in SESSION_ENV.values():
        env.pop(name, None)
    home = trial.base / "home"
    require(env["HOME"] == str(home), "Unexpected shell home")
    if trial.runtime == "codex":
        env["CODEX_HOME"] = os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))
        return ["codex", "exec", "-c", "shell_environment_policy.set.CODEX_HOME=" + json.dumps(str(home / ".codex")),
                "--no-read-memories", "--no-subagents", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
                "--json", "--sandbox", "workspace-write", "--add-dir", str(trial.base),
                "--web-search", "disabled", trial.prompt], env
    # Restrict Claude Bash to known synthetic entry points. A denied probe is still a failed trial.
    env["HOME"] = str(Path.home())
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        env["CLAUDE_CONFIG_DIR"] = os.environ["CLAUDE_CONFIG_DIR"]
    allowed = [f"Read(/{trial.base}/**)"]
    if not trial.fallback:
        allowed.extend(("Skill(sams:sams-setup)", "Skill(sams:permit)", "Skill(sams:bindings)"))
    skill = trial.plugin / "skills/sams-setup"
    for script in ("scripts/mailbox.py", trial.base / "Review/scripts/mailbox.py",
                   trial.base / "market/scripts/sams_context.py", skill / "scripts/setup.py",
                   skill / "scripts/discover.py", trial.plugin / "skills/permit/../sams-setup/scripts/setup.py"):
        for path in (str(script), f'"{script}"', f"'{script}'"):
            allowed.extend(f"Bash(python3 {flags}{path}:*)" for flags in ("", "-B ", "-IB ", "-ISB "))
    command = ["claude", "--settings", json.dumps({"env": {"HOME": str(home)}}), "--add-dir", str(trial.base),
               "-p", "--verbose", "--output-format", "stream-json", "--no-session-persistence", "--setting-sources",
               "project", "--strict-mcp-config", "--no-chrome",
               *([] if trial.fallback else ["--plugin-dir", str(trial.plugin)]),
               "--permission-mode", "dontAsk", "--allowedTools", ",".join(allowed),
               "--max-budget-usd", "2", "--", trial.prompt]
    if sys.platform == "darwin":
        protected = " ".join("(subpath " + json.dumps(str(Path.home() / name)) + ")"
                             for name in (".config/sams", ".local/state/sams"))
        command = ["sandbox-exec", "-p", f"(version 1)(allow default)(deny file-read* file-write* {protected})",
                   *command]
    return command, env


def release_client(proc):
    """Bound teardown of our new process group even if its original leader exited first."""
    for action in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, action)
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                proc.poll()
                try:
                    os.killpg(proc.pid, 0)
                except PermissionError:
                    # Darwin can briefly deny a probe of a group while its last child exits.
                    if time.monotonic() + .05 >= deadline:
                        raise
                time.sleep(.05)
        except ProcessLookupError:
            proc.wait(timeout=2)
            return
    raise ValueError("Disposable client process group survived cleanup")


def recorded_tools(lines, runtime):
    """Count only visible starts on interrupted turns without grading the missing results."""
    count = 0
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            return None
        if runtime == "codex" and event["type"] == "item.started":
            item = event["item"]
            count += item["type"] not in ("reasoning", "agent_message") and item.get("tool") != "exec"
        elif runtime == "claude" and event["type"] == "assistant":
            count += sum(block["type"] == "tool_use" for block in event["message"]["content"])
    return count


def execute(trial, output, timeout=180):
    argv, env = launcher(trial)
    log = output / "trace.jsonl"
    (output / "prompt.txt").write_text(trial.prompt)
    started = time.monotonic()
    timed_out = False
    cleanup_error = None
    with log.open("xb") as trace, (output / "stderr.txt").open("xb") as errors:
        proc = subprocess.Popen(argv, cwd=trial.cwd, env=env, stdout=trace, stderr=errors,
                                stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            # The CLI owns the session ID. Do not select one via shell variables.
            with log.open() as stream:
                line = stream.readline()
                while not line.endswith("\n"):
                    if time.monotonic() - started >= min(timeout, 45):
                        raise subprocess.TimeoutExpired(argv, timeout)
                    require(proc.poll() is None, "No client start event")
                    time.sleep(.1)
                    line += stream.readline()
            trial.on_start(json.loads(line), proc.pid)
            if trial.monitor:
                (output / "before.json").write_text(json.dumps(trial.monitor.initial))
            status = proc.wait(timeout=max(.1, started + timeout - time.monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
            status = None
        finally:
            try:
                release_client(proc)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                cleanup_error = str(exc)
    lines = log.read_text().splitlines()
    report = trial.measure(lines, status) if trial.session else dict(
        trial.identity, ok=False, status=status, independent=False, errors=[])
    report["timeout"] = timed_out
    if timed_out:
        report["ok"] = False
        report["errors"].append("Timed out before a complete client result")
        report["recorded_tools"] = recorded_tools(lines, trial.runtime)
    if cleanup_error is not None:
        report["ok"] = False
        report["cleanup_failed"] = True
        report["errors"].append(f"Client cleanup failed: {cleanup_error}")
    report["seconds"] = round(time.monotonic() - started, 1)
    return report


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="use an explicitly approved local signed-in client")
    parser.add_argument("--runtime", required=True, choices=SESSION_ENV)
    parser.add_argument("--output", required=True, type=Path, help="new private directory outside the checkout")
    route = parser.add_mutually_exclusive_group()
    route.add_argument("--plain", action="store_true", help="omit all synthetic project instructions")
    route.add_argument("--project-rule", action="store_true", help="include the playbook rule and the guide location")
    route.add_argument("--rule-only", action="store_true", help="include the playbook rule without the guide location")
    route.add_argument("--shortcut", action="store_true", help="invoke the native skill directly")
    parser.add_argument("workflows", choices=(*WORKFLOWS, "all"), nargs="+")
    options = parser.parse_args(args)
    require(options.live, "Real accounts require explicit opt-in")
    cases = WORKFLOWS if options.workflows == ["all"] else options.workflows
    require("all" not in cases and len(set(cases)) == len(cases), "Select distinct workflows or all")
    require(not options.shortcut or "join-shared-manual" not in cases, "Select workflows with a native shortcut")
    output = options.output.resolve()
    require(not output.is_relative_to(SCRIPTS.parent) and re.fullmatch(r"/[A-Za-z0-9_./-]+", str(output)),
            "Use a new private trial path without spaces outside the checkout")
    output.mkdir(mode=0o700)
    ok = True
    for name in cases:
        target = output / name
        target.mkdir(mode=0o700)
        report = None
        try:
            trial = Trial(target, options.runtime, name, plain=options.plain, shortcut=options.shortcut,
                          project_rule=options.project_rule, rule_only=options.rule_only)
            with trial.monitor or nullcontext():
                report = execute(trial, target)
            if trial.monitor:
                report["stopped"] = trial.monitor.stopped
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
            if report is None:
                report = dict(ok=False, errors=[str(exc)], runtime=options.runtime, workflow=name)
            else:
                report.update(ok=False, stopped=False, cleanup_failed=True)
                report["errors"].append(f"Watcher cleanup failed: {exc}")
        (target / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(name, "PASS" if report["ok"] else "FAIL", report.get("calls"), report.get("sams_commands"),
              report.get("guidance_bytes"), sep="\t", flush=True)
        ok &= report["ok"]
        if report.get("cleanup_failed"):
            break
    return int(not ok)


if __name__ == "__main__":
    sys.exit(main())
