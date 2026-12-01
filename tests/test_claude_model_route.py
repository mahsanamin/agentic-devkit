#!/usr/bin/env python3
"""Offline model routing tests. No credentials or network calls are used."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "scripts/a_s_claude_model_route"
loader = importlib.machinery.SourceFileLoader("model_route", str(HELPER))
spec = importlib.util.spec_from_loader(loader.name, loader)
router = importlib.util.module_from_spec(spec)
loader.exec_module(router)
SUB = "CLAUDE_CODE_SUBAGENT_MODEL"
FORCE = SUB + "_FORCE"


class ModelRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.cwd = self.home / "repo"
        self.cwd.mkdir()
        (self.cwd / ".git").touch()
        self.env = {"HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.home / ".claude")}

    def settings(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def route(self, *args, **env):
        return router.route(list(args), {**self.env, **env}, self.cwd)

    def test_native_routes_keep_tiers_and_explicit_tool_choice(self):
        for model in (None, "haiku", "sonnet[1m]", "opus", "claude-sonnet-4-6",
                      "us.anthropic.claude-sonnet-4-6-v1:0"):
            with self.subTest(model=model):
                env = {"ANTHROPIC_MODEL": model} if model else {}
                result = self.route(**env)
                self.assertNotIn(SUB, result)
                self.assertNotIn(FORCE, result)
        self.assertNotIn(FORCE, self.route(ANTHROPIC_BASE_URL="https://api.anthropic.com/"))
        # Canonical frontmatter stays tiered; native Agent input remains available.
        self.assertIn("\nmodel: haiku\n", (ROOT / "agents/a_sag_searcher.md").read_text())

    def test_custom_alias_forces_known_parent_even_without_base_url(self):
        result = self.route(ANTHROPIC_MODEL="session-model[1m]")
        self.assertEqual(result[SUB], "session-model[1m]")
        self.assertEqual(result[FORCE], "1")
        # FORCE overrides canonical frontmatter and suppresses invocation model
        # input according to Claude's documented contract, no local rewriting.
        self.assertEqual(result[SUB], router.route([], result, self.cwd)[SUB])

    def test_nested_launch_recomputes_automatic_route(self):
        first = self.route(ANTHROPIC_MODEL="first-model")
        second = router.route(["--model", "second-model"], first, self.cwd)
        self.assertEqual(second[SUB], "second-model")
        native = router.route(["--model", "opus"], first, self.cwd)
        self.assertNotIn(SUB, native)
        self.assertNotIn(FORCE, native)
        # A user changed the earlier automatic value: keep that override.
        first[SUB] = "operator-worker"
        self.assertEqual(router.route([], first, self.cwd)[SUB], "operator-worker")

    def test_custom_endpoint_uses_explicit_native_alias_too(self):
        result = self.route("--model", "sonnet", ANTHROPIC_BASE_URL="https://gateway.example.test")
        self.assertEqual(result[SUB], "sonnet")

    def test_cli_model_precedes_environment_and_settings(self):
        self.settings(self.home / ".claude/settings.json", {"model": "settings-model"})
        result = self.route("--model=cli-model", ANTHROPIC_MODEL="env-model")
        self.assertEqual(result[SUB], "cli-model")
        self.assertEqual(self.route(ANTHROPIC_MODEL="env-model")[SUB], "env-model")
        self.assertEqual(self.route()[SUB], "settings-model")
        self.assertNotIn(FORCE, self.route("--model", "opus", ANTHROPIC_MODEL="env-model"))

    def test_profile_and_project_routing_only(self):
        self.settings(self.home / ".claude/settings.json", {
            "env": {"ANTHROPIC_BASE_URL": "https://gateway.example.test", "OTHER": "private"},
            "model": "profile-model", "permissions": {"defaultMode": "default"}})
        self.settings(self.cwd / ".claude/settings.json", {"model": "project-model"})
        self.settings(self.cwd / ".claude/settings.local.json", {"model": "local-model"})
        with patch.object(Path, "cwd", return_value=self.cwd):
            result = router.route([], self.env, self.cwd / "nested")
        self.assertEqual(result[SUB], "local-model")
        self.assertNotIn("OTHER", result)
        self.assertEqual(set(result) - set(self.env), {SUB, FORCE, "A_CLAUDE_ROUTED_SUBAGENT_MODEL"})
        self.assertEqual(self.route("--setting-sources", "user")[SUB], "profile-model")
        self.assertNotIn(FORCE, self.route("--setting-sources="))

    def test_extra_settings_and_end_of_options(self):
        extra = '{"model":"extra-model"}'
        self.assertEqual(self.route("--settings", extra)[SUB], "extra-model")
        self.settings(self.cwd / "extra.json", {"model": "file-model"})
        self.assertEqual(self.route("--settings=extra.json")[SUB], "file-model")
        self.assertNotIn(FORCE, self.route("--", "--model", "not-an-option"))

    def test_operator_subagent_overrides_win(self):
        for extra in ({SUB: "supported-worker"}, {FORCE: "0"}, {SUB: "inherit", FORCE: "1"}):
            with self.subTest(extra=extra):
                env = {**self.env, "ANTHROPIC_MODEL": "session-model", **extra}
                self.assertEqual(router.route([], env, self.cwd), env)
        self.settings(self.home / ".claude/settings.json", {"env": {SUB: "configured-worker"}})
        self.assertNotIn(FORCE, self.route(ANTHROPIC_MODEL="session-model"))

    def test_non_session_commands_remain_usable_without_model(self):
        env = {**self.env, "ANTHROPIC_BASE_URL": "https://gateway.example.test"}
        for args in (["--version"], ["--help"], ["-h"], ["auth", "status"],
                     ["auth", "login"], ["update"], ["plugin", "list"], ["mcp", "list"],
                     ["config", "list"]):
            with self.subTest(args=args):
                self.assertEqual(router.route(args, env, self.cwd), env)
        # A help-looking prompt is not a bypass for a model session.
        with self.assertRaises(ValueError):
            router.route(["-p", "auth"], env, self.cwd)

    def test_unknown_custom_route_stops_without_guessing(self):
        for model in (None, "default"):
            env = {"ANTHROPIC_BASE_URL": "https://gateway.example.test"}
            if model:
                env["ANTHROPIC_MODEL"] = model
            with self.assertRaisesRegex(ValueError, "explicit working model"):
                self.route(**env)

    def test_malformed_settings_left_to_claude(self):
        path = self.home / ".claude/settings.json"
        path.parent.mkdir()
        path.write_text("{not-json")
        self.assertNotIn(FORCE, self.route())


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.calls = self.home / "calls.jsonl"
        stub = self.bin / "claude"
        stub.write_text('''#!/usr/bin/env python3
import json, os, sys
keys = ["CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "CLAUDE_CONFIG_DIR", "A_CLAUDE_MODEL_ROUTE_BIN"]
with open(os.environ["CALLS"], "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "env": {k:os.environ[k] for k in keys if k in os.environ}})+"\\n")
print(os.environ.get("STUB_ERROR", "stub ok"))
sys.exit(int(os.environ.get("STUB_STATUS", "0")))
''')
        stub.chmod(0o755)
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("ANTHROPIC_", "CLAUDE_", "A_CLAUDE_", "A_ROOT_", "A_AGENT_"))}
        self.env.update(HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}",
                        CALLS=str(self.calls), MY_WORKFLOW_DIR=str(ROOT),
                        ANTHROPIC_MODEL="session-model", A_REMOTE_CONTROL="off")

    def run_cli(self, command, **overrides):
        return subprocess.run(command, env={**self.env, **overrides}, cwd=self.home,
                              text=True, capture_output=True)

    def last_call(self):
        return json.loads(self.calls.read_text().splitlines()[-1])

    def assert_forced(self):
        self.assertEqual(self.last_call()["env"][SUB], "session-model")
        self.assertEqual(self.last_call()["env"][FORCE], "1")

    def test_shell_entry_bash_and_zsh(self):
        for shell in ("bash", "zsh"):
            with self.subTest(shell=shell):
                if not shutil.which(shell):
                    self.skipTest(f"{shell} not installed")
                result = self.run_cli([shell, "-c", f'. "{ROOT}/sourced/claude.sh"; claude "one prompt"'])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assert_forced()
                self.assertEqual(self.last_call()["argv"], ["one prompt"])

    def test_generated_profile_uses_its_own_route(self):
        (self.home / ".claude").mkdir()
        result = self.run_cli([str(ROOT / "scripts/a_c_claude_profile"), "add", "sampleProfile"],
                              A_CLAUDE_PROFILE_BIN=str(self.bin))
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = self.home / ".claude-profiles/sampleProfile/settings.profile.json"
        settings.write_text(json.dumps({"model": "session-model", "env": {
            "ANTHROPIC_BASE_URL": "https://gateway.example.test"}}))
        result = self.run_cli([str(self.bin / "sampleProfile"), "--model", "session-model", "prompt"],
                              ANTHROPIC_MODEL="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_forced()
        self.assertEqual(self.last_call()["env"]["CLAUDE_CONFIG_DIR"], str(settings.parent))
        # No backend selection or auto-routing persisted into profile settings.
        self.assertNotIn(SUB, json.loads((settings.parent / "settings.json").read_text()).get("env", {}))

    def test_dispatcher_binary_is_used_once_without_reentry(self):
        chosen = self.home / "chosen-vendor"
        shutil.copy2(self.bin / "claude", chosen)
        self.bin.joinpath("claude").write_text("#!/bin/sh\nexit 99\n")
        result = self.run_cli([str(HELPER), "a prompt"], A_CLAUDE_MODEL_ROUTE_BIN=str(chosen))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_forced()
        self.assertEqual(self.last_call()["argv"], ["a prompt"])
        self.assertNotIn("A_CLAUDE_MODEL_ROUTE_BIN", self.last_call()["env"])
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_remote_and_task_path_uses_helper(self):
        result = self.run_cli([str(ROOT / "scripts/a_c_claude_remote"), str(self.home), "prompt"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_forced()
        self.assertIn('a_c_claude_remote', (ROOT / "scripts/a_s_task_launch").read_text())

    def test_single_attempt_preserves_all_errors_and_exit_status(self):
        for error in ("unknown model haiku", 'not allowed to use model "haiku"',
                      "403 authentication failed", "permission denied", "429 rate limit",
                      "tool schema invalid", "503 service unavailable"):
            with self.subTest(error=error):
                self.calls.unlink(missing_ok=True)
                result = self.run_cli([str(HELPER), "--model", "session-model", "private prompt"],
                                      STUB_ERROR=error, STUB_STATUS="17")
                self.assertEqual(result.returncode, 17)
                self.assertEqual(result.stdout.strip(), error)
                self.assertEqual(len(self.calls.read_text().splitlines()), 1)
                self.assertEqual(self.last_call()["argv"], ["--model", "session-model", "private prompt"])
        # The launcher itself never writes prompt/error state or settings.
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["bin", "calls.jsonl"])


if __name__ == "__main__":
    unittest.main()
