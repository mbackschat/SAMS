"""Exercise runtime selection without launching any agent."""
import importlib
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from . import hosted_runtime, test_codex_busy, test_codex_terminal, test_opencode, test_pi


class RuntimePolicy(TestCase):
    def assert_enabled(self, module, name, enabled, **env):
        self.addCleanup(importlib.reload, module)
        with patch.dict(os.environ, env, clear=True):
            suite = getattr(importlib.reload(module), name)
            self.assertEqual(not getattr(suite, "__unittest_skip__", False), enabled)

    def test_legacy_flags_cannot_launch_external_runtimes(self):
        env = dict(SAMS_TEST_PI="1", SAMS_TEST_OPENCODE="/tmp/example")
        for module, suite in ((test_pi, "PiDelivery"), (test_opencode, "OpenCodeDelivery")):
            with self.subTest(suite=suite):
                self.assert_enabled(module, suite, False, **env)

    def test_only_selected_runtime_in_offline_hosted_container(self):
        env = dict(SAMS_HOSTED_RUNTIME="pi", RUNNER_ENVIRONMENT="github-hosted")
        with patch.dict(os.environ, env, clear=True), patch.object(hosted_runtime.sys, "platform", "linux"), \
                patch.object(hosted_runtime.os, "getuid", return_value=10001), \
                patch.object(hosted_runtime.Path, "is_file", return_value=True) as docker, \
                patch.object(hosted_runtime.socket, "if_nameindex", return_value=[(1, "lo")]) as interfaces:
            self.assertTrue(hosted_runtime.hosted("pi"))
            self.assertFalse(hosted_runtime.hosted("opencode"))
            os.environ["RUNNER_ENVIRONMENT"] = "self-hosted"
            self.assertFalse(hosted_runtime.hosted("pi"))
            os.environ.update(env)
            docker.return_value = False
            self.assertFalse(hosted_runtime.hosted("pi"))
            docker.return_value = True
            interfaces.return_value = [(1, "lo"), (2, "eth0")]
            self.assertFalse(hosted_runtime.hosted("pi"))

    def test_workflow_isolates_real_agents(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/runtime-checks.yml").read_text()
        for option in ("t3)", "pi)", "opencode)", "tags: ['v*']", "branches: [main", "permissions: {}", "runs-on: ubuntu-", "--network none", "--read-only",
                       "--cap-drop ALL", "--security-opt=no-new-privileges", "sha256sum -c", "sha512sum -c"):
            self.assertIn(option, workflow)
        for option in ("self-hosted", "--privileged", "--mount", "--volume", " -v ", "secrets.", "pull_request_target"):
            self.assertNotIn(option, workflow)
        for shard in range(4):
            self.assertIn(f"suite-{shard}", workflow)
        for guide in ("PI", "OPENCODE"):
            self.assertNotIn("SAMS_TEST_", (root / "docs/runtimes" / (guide + ".md")).read_text())

    def test_codex_remains_opt_in(self):
        self.assert_enabled(test_codex_busy, "BusyTurn", False)
        self.assert_enabled(test_codex_busy, "BusyTurn", True, SAMS_TEST_CODEX="1")
        self.assert_enabled(test_codex_terminal, "CodexTerminal", False)
